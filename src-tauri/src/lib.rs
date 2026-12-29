// SPDX-License-Identifier: AGPL-3.0-or-later
//! The Tally shell: one window, and the engine running beside it.

pub mod addons;
pub mod engine;
pub mod files;
pub mod guard;
pub mod log;
pub mod menu;
pub mod picture;
mod policy;
pub mod report;
pub mod update;

use std::ffi::OsString;
use std::path::{Path, PathBuf};

use engine::{Config, EngineCommand, EngineStatus, Supervisor};
use tauri::{Emitter, Manager, RunEvent};

/// Emitted with an [`EngineStatus`] whenever the engine's state changes.
pub const STATUS_EVENT: &str = "engine://status";

/// The engine's address, token and state, for the interface to start with.
#[tauri::command]
fn engine_info(supervisor: tauri::State<'_, Supervisor>) -> EngineStatus {
    supervisor.status()
}

/// Ends a long analysis by restarting the engine.
#[tauri::command]
fn engine_cancel(supervisor: tauri::State<'_, Supervisor>) {
    supervisor.cancel();
}

/// Tries the engine again after it failed too often.
#[tauri::command]
fn engine_restart(supervisor: tauri::State<'_, Supervisor>) {
    supervisor.restart();
}

pub fn run() {
    #[cfg(target_os = "linux")]
    nvidia_workaround();

    let app = tauri::Builder::default()
        // A second launch, such as a double-clicked .tally file, hands its
        // files to the running app instead of starting another engine.
        .plugin(tauri_plugin_single_instance::init(|app, args, cwd| {
            files::open_from_system(app, files::paths_from_args(args, Path::new(&cwd)));
        }))
        .plugin(tauri_plugin_dialog::init())
        // Windows open where and at the size they were last closed (#149).
        // Visibility is left alone, so a window never comes back hidden.
        .plugin(
            tauri_plugin_window_state::Builder::default()
                .with_state_flags(
                    tauri_plugin_window_state::StateFlags::all()
                        - tauri_plugin_window_state::StateFlags::VISIBLE,
                )
                .build(),
        )
        .on_window_event(guard::on_window_event)
        .on_menu_event(|app, event| menu::on_menu_event(app, event.id().as_ref()))
        .setup(|app| {
            log::init_for(app.handle());
            log::shell(format!("Tally {} starting", app.package_info().version));
            app.manage(files::Files::load(app.handle()));
            app.manage(guard::Guard::default());
            app.manage(update::Updates::load(app.handle()));
            if let Some(updater) = update::plugin() {
                app.handle().plugin(updater)?;
            }
            update::check_after_launch(app.handle());
            app.set_menu(menu::build(app.handle())?)?;
            let cwd = std::env::current_dir().unwrap_or_default();
            files::open_from_system(
                app.handle(),
                files::paths_from_args(std::env::args_os(), &cwd),
            );
            let command = engine_command(app.handle())?;
            let handle = app.handle().clone();
            // How long the engine takes to answer, in the log, so a slow
            // computer's start-up can be read from a bug report (#32, #108).
            let since = std::sync::Mutex::new(std::time::Instant::now());
            let supervisor = Supervisor::start(command, Config::default(), move |status| {
                let mut since = since.lock().unwrap_or_else(|e| e.into_inner());
                let took = match status.state {
                    engine::EngineState::Starting | engine::EngineState::Restarting => {
                        *since = std::time::Instant::now();
                        String::new()
                    }
                    engine::EngineState::Ready => {
                        format!(" after {:.1} s", since.elapsed().as_secs_f64())
                    }
                    _ => String::new(),
                };
                log::shell(format!(
                    "engine {:?}{took}{}",
                    status.state,
                    status
                        .message
                        .as_deref()
                        .map(|m| format!(": {m}"))
                        .unwrap_or_default()
                ));
                let ready = status.state == engine::EngineState::Ready;
                let _ = handle.emit(STATUS_EVENT, status);
                if ready {
                    files::engine_ready(&handle);
                }
            });
            app.manage(supervisor);
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            engine_info,
            engine_cancel,
            engine_restart,
            menu::pick_data_files_command,
            menu::new_window_command,
            menu::choose_menu_item,
            files::recent_files,
            files::add_recent_file,
            files::take_pending_opens,
            files::pick_save_path,
            files::pick_new_folder,
            files::save_picked_file,
            files::open_saved,
            picture::svg_to_png,
            report::export_pdf,
            report::check_fonts,
            log::log_folder,
            log::open_log_folder,
            guard::set_unsaved,
            guard::close_window,
            update::update_status,
            update::set_update_checks,
            update::check_for_updates,
            update::install_update,
            update::page_shows_update_prompts,
            addons::addon_status,
            addons::install_addon,
            addons::remove_addon
        ])
        .build(tauri::generate_context!())
        .expect("Tally could not start");

    app.run(|app, event| {
        match event {
            // Quitting waits while a window holds unsaved work (#157).
            RunEvent::ExitRequested { api, .. } => {
                if guard::hold_exit(app) {
                    api.prevent_exit();
                }
            }
            RunEvent::Exit => {
                if let Some(supervisor) = app.try_state::<Supervisor>() {
                    supervisor.shutdown();
                }
            }
            // macOS hands a double-clicked file over as an event, not an argument.
            #[cfg(any(target_os = "macos", target_os = "ios"))]
            RunEvent::Opened { urls } => {
                let paths = urls
                    .into_iter()
                    .filter_map(|u| u.to_file_path().ok())
                    .collect();
                files::open_from_system(app, paths);
            }
            _ => {}
        }
    });
}

/// Works out how to start the engine.
///
/// Python, first found wins:
/// 1. `TALLY_PYTHON`, for development against a virtual environment;
/// 2. the runtime bundled with the app in `pyembed/` (see ENGINE.md);
/// 3. `python3` (or `python` on Windows) on PATH, for development only.
///
/// What it runs: `-m $TALLY_ENGINE_MODULE` when that is set, otherwise
/// `-m tally_engine` when the bundled runtime is present, otherwise the stub
/// engine in `stub-engine/`, until the real engine is in place (issue #4).
fn engine_command(app: &tauri::AppHandle) -> Result<EngineCommand, Box<dyn std::error::Error>> {
    let resources = app.path().resource_dir().ok();
    let bundled = resources
        .as_deref()
        .map(bundled_python)
        .filter(|p| p.is_file());

    let (program, mut args): (PathBuf, Vec<OsString>) =
        match (std::env::var_os("TALLY_PYTHON"), &bundled) {
            (Some(python), _) => (python.into(), vec![]),
            // -I: ignore PYTHON* variables and the user's site-packages, so the
            // bundled runtime only ever sees the packages shipped with it.
            (None, Some(python)) => (python.clone(), vec!["-I".into()]),
            (None, None) => (
                if cfg!(windows) { "python" } else { "python3" }.into(),
                vec![],
            ),
        };

    match std::env::var_os("TALLY_ENGINE_MODULE") {
        Some(module) => args.extend(["-m".into(), module]),
        None if bundled.is_some() => args.extend(["-m".into(), "tally_engine".into()]),
        None => args.push(stub_script(resources.as_deref())?.into_os_string()),
    }

    let mut env = Vec::new();
    // Folders that may hold an add-on, whether they exist yet or not; the
    // engine adds those that do to sys.path (#137).
    let addons = std::env::join_paths(addons::search_path(app))?;
    env.push(("TALLY_ADDONS_PATH".into(), addons));
    if policy::disables_plugins() {
        env.push(("TALLY_PLUGINS".into(), "off".into()));
    }
    if let Ok(data) = app.path().app_data_dir() {
        std::fs::create_dir_all(&data)?;
        env.push(("TALLY_DATA_DIR".into(), data.into_os_string()));
    }
    Ok(EngineCommand { program, args, env })
}

fn bundled_python(resources: &Path) -> PathBuf {
    let root = resources.join("pyembed").join("python");
    if cfg!(windows) {
        root.join("python.exe")
    } else {
        root.join("bin").join("python3")
    }
}

fn stub_script(resources: Option<&Path>) -> Result<PathBuf, String> {
    let relative = Path::new("stub-engine").join("stub_engine.py");
    let candidates = resources
        .map(|r| r.join(&relative))
        .into_iter()
        .chain([Path::new(env!("CARGO_MANIFEST_DIR")).join(&relative)]);
    for candidate in candidates {
        if candidate.is_file() {
            return Ok(candidate);
        }
    }
    Err("the stub engine is missing from this build".into())
}

/// WebKitGTK's DMA-BUF renderer draws a blank or flickering window with
/// some NVIDIA drivers (issue #12; see LINUX-GRAPHICS.md). Until that is
/// checked on real hardware, turn it off when NVIDIA's own driver is loaded.
/// Setting `WEBKIT_DISABLE_DMABUF_RENDERER` yourself, to anything, wins.
#[cfg(target_os = "linux")]
fn nvidia_workaround() {
    const VAR: &str = "WEBKIT_DISABLE_DMABUF_RENDERER";
    if std::env::var_os(VAR).is_none() && Path::new("/proc/driver/nvidia/version").exists() {
        // Runs before Tauri starts any thread, so nothing reads the
        // environment while it changes.
        std::env::set_var(VAR, "1");
    }
}
