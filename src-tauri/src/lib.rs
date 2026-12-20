// SPDX-License-Identifier: AGPL-3.0-or-later
//! The Tally shell: one window, and the engine running beside it.

pub mod engine;
pub mod menu;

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
        .plugin(tauri_plugin_dialog::init())
        .menu(menu::build)
        .on_menu_event(|app, event| menu::on_menu_event(app, event.id().as_ref()))
        .setup(|app| {
            let command = engine_command(app.handle())?;
            let handle = app.handle().clone();
            let supervisor = Supervisor::start(command, Config::default(), move |status| {
                let _ = handle.emit(STATUS_EVENT, status);
            });
            app.manage(supervisor);
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            engine_info,
            engine_cancel,
            engine_restart,
            menu::pick_data_file_command,
            menu::new_window_command
        ])
        .build(tauri::generate_context!())
        .expect("Tally could not start");

    app.run(|app, event| {
        if let RunEvent::Exit = event {
            if let Some(supervisor) = app.try_state::<Supervisor>() {
                supervisor.shutdown();
            }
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
