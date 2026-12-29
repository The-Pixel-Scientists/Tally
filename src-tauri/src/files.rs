// SPDX-License-Identifier: AGPL-3.0-or-later
//! The shell's half of project files (issue #22): recent files, files the
//! system asks Tally to open (a double-clicked `.tally` file, or a second
//! launch), and the Save As dialog.
//!
//! The engine reads and writes the files themselves. The shell only finds
//! paths and passes them to the interface, which hands them to the engine.

use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter, Manager, Runtime, WebviewWindow};
use tauri_plugin_dialog::{DialogExt, FileDialogBuilder};

/// How many recent files the File menu lists.
pub const RECENT_LIMIT: usize = 10;

/// Emitted to the front window when files wait in `take_pending_opens`.
pub const PENDING_EVENT: &str = "file://pending";

/// Emitted to one window with a [`SaveAs`] after File > Save As.
pub const SAVE_AS_EVENT: &str = "file://save-as";

#[derive(Clone, Debug, Serialize)]
pub struct SaveAs {
    pub path: PathBuf,
}

/// Recent files, newest first, kept in `recent.json` in the app's config
/// folder.
#[derive(Debug, Default, Serialize, Deserialize, PartialEq, Eq)]
pub struct Recent {
    pub paths: Vec<PathBuf>,
}

impl Recent {
    /// Puts `path` first, without repeats, and keeps the newest
    /// [`RECENT_LIMIT`].
    pub fn add(&mut self, path: PathBuf) {
        self.paths.retain(|p| p != &path);
        self.paths.insert(0, path);
        self.paths.truncate(RECENT_LIMIT);
    }

    pub fn load(file: &Path) -> Self {
        fs::read(file)
            .ok()
            .and_then(|bytes| serde_json::from_slice(&bytes).ok())
            .unwrap_or_default()
    }

    pub fn save(&self, file: &Path) -> std::io::Result<()> {
        if let Some(dir) = file.parent() {
            fs::create_dir_all(dir)?;
        }
        let tmp = file.with_extension("json.tmp");
        fs::write(&tmp, serde_json::to_vec_pretty(self)?)?;
        fs::rename(tmp, file)
    }
}

/// The shell's file state, managed by Tauri.
#[derive(Default)]
pub struct Files {
    recent: Mutex<Recent>,
    /// Paths the system asked us to open before a window could take them.
    pending: Mutex<Vec<PathBuf>>,
    /// Paths the save dialog returned, each usable once by
    /// `save_picked_file` within [`PICK_LIFETIME`].
    picked: Mutex<Vec<(PathBuf, Instant)>>,
    /// Every path the save dialog returned in this run, for `open_saved`.
    saved: Mutex<Vec<PathBuf>>,
    /// Folders `pick_new_folder` made in this run, for a set of files.
    made_folders: Mutex<Vec<PathBuf>>,
    /// The folder of the last file chosen in a file dialog this run.
    last_folder: Mutex<Option<PathBuf>>,
}

/// How long a path from the save dialog stays writable.
pub const PICK_LIFETIME: Duration = Duration::from_secs(5 * 60);

/// The kinds of file `open_saved` opens, as saveFile.ts offers them.
const OPENS: [&str; 9] = [
    "docx", "pptx", "xlsx", "pdf", "csv", "html", "svg", "png", "zip",
];

/// Largest file the page may save through the shell.
const MAX_SAVE: usize = 256 * 1024 * 1024;

impl Files {
    fn remember_pick(&self, path: PathBuf) {
        let mut picked = self.picked.lock().unwrap_or_else(|p| p.into_inner());
        picked.retain(|(_, at)| at.elapsed() < PICK_LIFETIME);
        picked.push((path.clone(), Instant::now()));
        self.saved
            .lock()
            .unwrap_or_else(|p| p.into_inner())
            .push(path);
    }

    /// Whether `path` may be handed to the system to open: the person chose
    /// it in the save dialog in this run, it is there, and it is a paper or
    /// a picture. A script is never opened, as some systems would run it.
    fn may_open(&self, path: &Path) -> bool {
        let kind = path
            .extension()
            .and_then(|e| e.to_str())
            .map(str::to_ascii_lowercase);
        kind.is_some_and(|k| OPENS.contains(&k.as_str()))
            && self
                .saved
                .lock()
                .unwrap_or_else(|p| p.into_inner())
                .iter()
                .any(|p| p == path)
            && path.is_file()
    }

    /// Takes `path` off the list if the dialog returned it recently.
    pub(crate) fn take_pick(&self, path: &Path) -> bool {
        let mut picked = self.picked.lock().unwrap_or_else(|p| p.into_inner());
        picked.retain(|(_, at)| at.elapsed() < PICK_LIFETIME);
        match picked.iter().position(|(p, _)| p == path) {
            Some(i) => {
                picked.remove(i);
                true
            }
            None => false,
        }
    }

    /// Whether the page may write to `path`: the save dialog just returned
    /// it, or it is a file not there yet, directly inside a folder made for
    /// a set of files.
    pub(crate) fn may_write(&self, path: &Path) -> bool {
        self.take_pick(path) || {
            let folders = self.made_folders.lock().unwrap_or_else(|p| p.into_inner());
            path.file_name().is_some()
                && path
                    .parent()
                    .is_some_and(|parent| folders.iter().any(|f| f == parent))
                && !path.exists()
        }
    }

    fn remember_folder(&self, folder: PathBuf) {
        self.made_folders
            .lock()
            .unwrap_or_else(|p| p.into_inner())
            .push(folder);
    }
}

/// Makes a folder called `name` in `parent`, or `name (2)` and so on where
/// there is one already, so nothing already there is written over. A name
/// is one step: characters that no system, or only some, allow in a name
/// become underscores.
fn new_folder(parent: &Path, name: &str) -> std::io::Result<PathBuf> {
    let name: String = name
        .chars()
        .map(|c| match c {
            '/' | '\\' | ':' | '*' | '?' | '"' | '<' | '>' | '|' => '_',
            c if c.is_control() => '_',
            c => c,
        })
        .take(120)
        .collect();
    let name = match name.trim_matches(|c: char| c == '.' || c.is_whitespace()) {
        "" => "Tally files",
        name => name,
    };
    let mut n = 1;
    loop {
        let folder = parent.join(if n == 1 {
            name.to_string()
        } else {
            format!("{name} ({n})")
        });
        match fs::create_dir(&folder) {
            Ok(()) => return Ok(folder),
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists && n < 1000 => n += 1,
            Err(e) => return Err(e),
        }
    }
}

/// Writes `bytes` beside `path`, then moves the file into place, so a
/// half-written file never sits at the path.
pub fn write_atomically(path: &Path, bytes: &[u8]) -> std::io::Result<()> {
    let name = path
        .file_name()
        .map(|n| n.to_string_lossy().into_owned())
        .unwrap_or_default();
    let tmp = path.with_file_name(format!(".{name}.tally-saving"));
    fs::write(&tmp, bytes)?;
    // A file saved over keeps who may read it (#257).
    if let Ok(meta) = fs::metadata(path) {
        let _ = fs::set_permissions(&tmp, meta.permissions());
    }
    fs::rename(&tmp, path).inspect_err(|_| {
        let _ = fs::remove_file(&tmp);
    })
}

fn recent_file<R: Runtime>(app: &AppHandle<R>) -> Option<PathBuf> {
    app.path()
        .app_config_dir()
        .ok()
        .map(|d| d.join("recent.json"))
}

impl Files {
    pub fn load<R: Runtime>(app: &AppHandle<R>) -> Self {
        let recent = recent_file(app)
            .map(|f| Recent::load(&f))
            .unwrap_or_default();
        Self {
            recent: Mutex::new(recent),
            pending: Mutex::default(),
            picked: Mutex::default(),
            saved: Mutex::default(),
            made_folders: Mutex::default(),
            last_folder: Mutex::default(),
        }
    }

    pub fn recent(&self) -> Vec<PathBuf> {
        self.recent
            .lock()
            .map(|r| r.paths.clone())
            .unwrap_or_default()
    }
}

/// Where a file dialog starts (#253): the folder of the last file chosen in
/// one this run, else that of the most recent file still there, else the
/// Documents folder, else home. Without this the dialog starts in the
/// process's working folder, which is `/` when macOS starts an app.
pub fn start_folder<R: Runtime>(app: &AppHandle<R>) -> Option<PathBuf> {
    let files = app.state::<Files>();
    let last = files
        .last_folder
        .lock()
        .unwrap_or_else(|p| p.into_inner())
        .clone();
    let path = app.path();
    first_folder(
        last.into_iter()
            .chain(
                files
                    .recent()
                    .iter()
                    .filter_map(|p| p.parent().map(Path::to_path_buf)),
            )
            .chain(path.document_dir().ok())
            .chain(path.home_dir().ok()),
    )
}

fn first_folder(candidates: impl IntoIterator<Item = PathBuf>) -> Option<PathBuf> {
    candidates
        .into_iter()
        .find(|p| p.is_absolute() && p.is_dir())
}

/// Notes the folder of a file chosen in a dialog, for the next dialog.
pub fn chose<R: Runtime>(app: &AppHandle<R>, file: &Path) {
    if let Some(folder) = file.parent().filter(|f| !f.as_os_str().is_empty()) {
        *app.state::<Files>()
            .last_folder
            .lock()
            .unwrap_or_else(|p| p.into_inner()) = Some(folder.to_path_buf());
    }
}

/// Adds a file to the recent list, saves it and rebuilds the menu.
pub fn add_recent<R: Runtime>(app: &AppHandle<R>, path: PathBuf) {
    let files = app.state::<Files>();
    let mut recent = files.recent.lock().unwrap_or_else(|p| p.into_inner());
    recent.add(path);
    if let Some(file) = recent_file(app) {
        if let Err(e) = recent.save(&file) {
            crate::log::shell(format!("could not save the recent files list: {e}"));
        }
    }
    drop(recent);
    crate::menu::refresh(app);
}

pub fn clear_recent<R: Runtime>(app: &AppHandle<R>) {
    let files = app.state::<Files>();
    let mut recent = files.recent.lock().unwrap_or_else(|p| p.into_inner());
    *recent = Recent::default();
    if let Some(file) = recent_file(app) {
        let _ = recent.save(&file);
    }
    drop(recent);
    crate::menu::refresh(app);
}

/// The files named on a command line, as the system passes a double-clicked
/// file on Windows and Linux. Flags and anything that is not a file are
/// skipped. Relative paths are taken from `cwd`.
pub fn paths_from_args<I, S>(args: I, cwd: &Path) -> Vec<PathBuf>
where
    I: IntoIterator<Item = S>,
    S: Into<std::ffi::OsString>,
{
    args.into_iter()
        .skip(1)
        .map(|a| PathBuf::from(a.into()))
        .filter(|p| !p.as_os_str().to_string_lossy().starts_with('-'))
        .map(|p| if p.is_absolute() { p } else { cwd.join(p) })
        .filter(|p| p.is_file())
        .collect()
}

/// Files the system asked Tally to open, from the command line at launch,
/// a second launch, or a double-click on macOS. They wait in a queue, and
/// the front window gets a `file://pending` event; the interface collects
/// them with `take_pending_opens` on that event and once when its page
/// starts, so none is lost while the page is still loading.
pub fn open_from_system<R: Runtime>(app: &AppHandle<R>, paths: Vec<PathBuf>) {
    if paths.is_empty() {
        return;
    }
    for path in &paths {
        add_recent(app, path.clone());
    }
    app.state::<Files>()
        .pending
        .lock()
        .unwrap_or_else(|p| p.into_inner())
        .extend(paths);
    if let Some(window) = crate::menu::front_window(app) {
        let _ = window.unminimize();
        let _ = window.set_focus();
        let _ = window.emit_to(window.label(), PENDING_EVENT, ());
    }
}

/// Gives a file dialog the window that asked for it. Without an owner,
/// Windows puts the dialog where it likes, such as on another monitor
/// (#325), and leaves the window behind it in use.
pub fn over<R: Runtime>(
    dialog: FileDialogBuilder<R>,
    owner: Option<&WebviewWindow<R>>,
) -> FileDialogBuilder<R> {
    match owner {
        #[cfg(any(windows, target_os = "macos"))]
        Some(window) => dialog.set_parent(window),
        _ => dialog,
    }
}

/// Shows the Save As dialog for a project over `window` and sends it the path.
pub fn save_as<R: Runtime>(app: &AppHandle<R>, window: &WebviewWindow<R>) {
    let handle = app.clone();
    let label = window.label().to_string();
    let mut dialog = over(app.dialog().file(), Some(window))
        .set_title("Save project")
        .add_filter("Tally projects", &["tally"])
        .set_file_name("Untitled.tally");
    if let Some(folder) = start_folder(app) {
        dialog = dialog.set_directory(folder);
    }
    dialog.save_file(move |file| {
        let Some(mut path) = file.and_then(|f| f.into_path().ok()) else {
            return;
        };
        if path.extension().is_none() {
            path.set_extension("tally");
        }
        chose(&handle, &path);
        let _ = handle.emit_to(label.as_str(), SAVE_AS_EVENT, SaveAs { path });
    });
}

/// A file type offered in a save dialog.
#[derive(Clone, Debug, Deserialize)]
pub struct Filter {
    pub name: String,
    pub extensions: Vec<String>,
}

/// Shows the system's save dialog, for exports. Returns the path chosen,
/// with the first filter's extension added if the user typed none, or
/// nothing if they cancelled. The engine writes the file itself.
#[tauri::command]
pub async fn pick_save_path<R: Runtime>(
    app: AppHandle<R>,
    window: WebviewWindow<R>,
    name: Option<String>,
    filters: Option<Vec<Filter>>,
) -> Option<PathBuf> {
    let filters = filters.unwrap_or_default();
    let mut dialog = over(app.dialog().file().set_title("Save"), Some(&window));
    if let Some(folder) = start_folder(&app) {
        dialog = dialog.set_directory(folder);
    }
    if let Some(name) = &name {
        dialog = dialog.set_file_name(name);
    }
    for f in &filters {
        let exts: Vec<&str> = f.extensions.iter().map(String::as_str).collect();
        dialog = dialog.add_filter(&f.name, &exts);
    }
    let (tx, rx) = std::sync::mpsc::channel();
    dialog.save_file(move |file| {
        let _ = tx.send(file.and_then(|f| f.into_path().ok()));
    });
    let path = tauri::async_runtime::spawn_blocking(move || rx.recv().ok().flatten())
        .await
        .ok()
        .flatten()?;
    let default_ext = filters.first().and_then(|f| f.extensions.first()).cloned();
    let path = with_extension(path, default_ext.as_deref());
    chose(&app, &path);
    app.state::<Files>().remember_pick(path.clone());
    Some(path)
}

/// Asks where a set of files should go, and makes a new folder called
/// `name` for them there. Returns the folder, or nothing if they cancelled.
/// The engine writes most files itself; `export_pdf` and
/// `save_picked_file` may write new files directly inside this folder.
#[tauri::command]
pub async fn pick_new_folder<R: Runtime>(
    app: AppHandle<R>,
    window: WebviewWindow<R>,
    name: String,
) -> Result<Option<PathBuf>, String> {
    let mut dialog = over(
        app.dialog()
            .file()
            .set_title("Choose where the new folder goes"),
        Some(&window),
    );
    if let Some(folder) = start_folder(&app) {
        dialog = dialog.set_directory(folder);
    }
    let (tx, rx) = std::sync::mpsc::channel();
    dialog.pick_folder(move |folder| {
        let _ = tx.send(folder.and_then(|f| f.into_path().ok()));
    });
    let made = tauri::async_runtime::spawn_blocking(move || {
        let Some(parent) = rx.recv().ok().flatten() else {
            return Ok(None);
        };
        new_folder(&parent, &name)
            .map(Some)
            .map_err(|e| format!("Could not make a folder there: {e}"))
    })
    .await
    .map_err(|e| e.to_string())??;
    if let Some(folder) = &made {
        chose(&app, folder);
        app.state::<Files>().remember_folder(folder.clone());
    }
    Ok(made)
}

/// Saves something the page made itself, such as a chart as SVG or PNG, to
/// a path the save dialog returned in this run, once, within five minutes,
/// or to a new file in a folder [`pick_new_folder`] made. `data` is base64.
/// Refuses any other path, so this is never a general way to write files.
#[tauri::command]
pub async fn save_picked_file<R: Runtime>(
    app: AppHandle<R>,
    path: PathBuf,
    data: String,
) -> Result<PathBuf, String> {
    if !app.state::<Files>().may_write(&path) {
        return Err("Tally can only save to a place you just chose in the save dialog.".into());
    }
    if data.len() > MAX_SAVE / 3 * 4 + 4 {
        return Err("That is larger than Tally can save this way.".into());
    }
    let bytes = {
        use base64::Engine;
        base64::engine::general_purpose::STANDARD
            .decode(data.trim())
            .map_err(|_| "The data to save was not in the expected form.".to_string())?
    };
    let target = path.clone();
    tauri::async_runtime::spawn_blocking(move || write_atomically(&target, &bytes))
        .await
        .map_err(|e| e.to_string())?
        .map_err(|e| format!("Could not save the file: {e}"))?;
    Ok(path)
}

/// Opens a file that was just saved in the program the system keeps for its
/// kind, Word for a report. Refuses any path the save dialog did not return.
#[tauri::command]
pub fn open_saved(files: tauri::State<'_, Files>, path: PathBuf) -> Result<(), String> {
    if !files.may_open(&path) {
        return Err("Tally only opens a file you just saved from it.".into());
    }
    crate::log::open_with_system(&path).map_err(|e| e.to_string())
}

/// Adds `ext` when the path has no extension.
pub fn with_extension(mut path: PathBuf, ext: Option<&str>) -> PathBuf {
    if path.extension().is_none() {
        if let Some(ext) = ext {
            path.set_extension(ext);
        }
    }
    path
}

/// The recent files list, newest first.
#[tauri::command]
pub fn recent_files(files: tauri::State<'_, Files>) -> Vec<PathBuf> {
    files.recent()
}

/// Records a file the interface opened or saved, for File > Open Recent.
#[tauri::command]
pub fn add_recent_file<R: Runtime>(app: AppHandle<R>, path: PathBuf) {
    add_recent(&app, path);
}

/// Files the system asked Tally to open before the interface was
/// listening. Each is returned once. While the engine is still starting
/// nothing is returned and the files stay queued, because the page could
/// not open them yet; [`engine_ready`] sends `file://pending` again (#187).
#[tauri::command]
pub fn take_pending_opens<R: Runtime>(app: AppHandle<R>) -> Vec<PathBuf> {
    let ready = app
        .try_state::<crate::engine::Supervisor>()
        .map_or(true, |s| {
            s.status().state == crate::engine::EngineState::Ready
        });
    if !ready {
        return Vec::new();
    }
    std::mem::take(
        &mut *app
            .state::<Files>()
            .pending
            .lock()
            .unwrap_or_else(|p| p.into_inner()),
    )
}

/// Called when the engine becomes ready: tells the front window about any
/// files still waiting, such as the one Tally was launched to open.
pub fn engine_ready<R: Runtime>(app: &AppHandle<R>) {
    let waiting = app.try_state::<Files>().is_some_and(|f| {
        !f.pending
            .lock()
            .unwrap_or_else(|p| p.into_inner())
            .is_empty()
    });
    if waiting {
        if let Some(window) = crate::menu::front_window(app) {
            let _ = window.emit_to(window.label(), PENDING_EVENT, ());
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[cfg(unix)]
    #[test]
    fn saving_over_a_file_keeps_its_permissions() {
        use std::os::unix::fs::PermissionsExt;
        let dir = std::env::temp_dir().join(format!("tally-perm-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let file = dir.join("chart.png");
        fs::write(&file, b"old").unwrap();
        fs::set_permissions(&file, fs::Permissions::from_mode(0o640)).unwrap();
        write_atomically(&file, b"new").unwrap();
        assert_eq!(fs::read(&file).unwrap(), b"new");
        assert_eq!(
            fs::metadata(&file).unwrap().permissions().mode() & 0o777,
            0o640
        );
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn only_a_paper_just_saved_is_opened() {
        let dir = std::env::temp_dir().join(format!("tally-open-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let files = Files::default();
        for name in ["report.docx", "again.py", "other.docx"] {
            fs::write(dir.join(name), b"x").unwrap();
        }
        files.remember_pick(dir.join("report.docx"));
        files.remember_pick(dir.join("again.py"));
        files.remember_pick(dir.join("gone.docx"));
        assert!(files.may_open(&dir.join("report.docx")));
        assert!(!files.may_open(&dir.join("again.py"))); // a script would run
        assert!(!files.may_open(&dir.join("gone.docx"))); // not there
        assert!(!files.may_open(&dir.join("other.docx"))); // never chosen
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn dialogs_start_in_the_first_folder_that_is_there() {
        let here = std::env::temp_dir();
        let gone = here.join("tally-no-such-folder-252");
        assert_eq!(
            first_folder([gone.clone(), here.clone()]),
            Some(here.clone())
        );
        assert_eq!(
            first_folder([PathBuf::from("relative"), here.clone()]),
            Some(here)
        );
        assert_eq!(first_folder([gone]), None);
    }

    #[test]
    fn recent_list_moves_repeats_to_the_front_and_stays_short() {
        let mut recent = Recent::default();
        for i in 0..15 {
            recent.add(PathBuf::from(format!("/data/{i}.tally")));
        }
        assert_eq!(recent.paths.len(), RECENT_LIMIT);
        assert_eq!(recent.paths[0], PathBuf::from("/data/14.tally"));
        recent.add(PathBuf::from("/data/10.tally"));
        assert_eq!(recent.paths[0], PathBuf::from("/data/10.tally"));
        assert_eq!(recent.paths.len(), RECENT_LIMIT);
        assert_eq!(
            recent
                .paths
                .iter()
                .filter(|p| p.ends_with("10.tally"))
                .count(),
            1
        );
    }

    #[test]
    fn recent_list_survives_a_round_trip_and_a_bad_file() {
        let dir = std::env::temp_dir().join(format!("tally-recent-{}", std::process::id()));
        let file = dir.join("recent.json");
        let mut recent = Recent::default();
        recent.add(PathBuf::from("/data/survey.tally"));
        recent.save(&file).unwrap();
        assert_eq!(Recent::load(&file), recent);

        fs::write(&file, b"not json").unwrap();
        assert_eq!(Recent::load(&file), Recent::default());
        let _ = fs::remove_dir_all(dir);
    }

    #[test]
    fn save_paths_get_the_filter_extension_only_when_missing() {
        assert_eq!(
            with_extension(PathBuf::from("/out/report"), Some("docx")),
            PathBuf::from("/out/report.docx")
        );
        assert_eq!(
            with_extension(PathBuf::from("/out/report.xlsx"), Some("docx")),
            PathBuf::from("/out/report.xlsx")
        );
        assert_eq!(
            with_extension(PathBuf::from("/out/report"), None),
            PathBuf::from("/out/report")
        );
    }

    #[test]
    fn a_picked_path_is_writable_once() {
        let files = Files::default();
        let path = PathBuf::from("/out/chart.svg");
        assert!(!files.take_pick(&path));
        files.remember_pick(path.clone());
        assert!(!files.take_pick(Path::new("/out/other.svg")));
        assert!(files.take_pick(&path));
        assert!(!files.take_pick(&path), "a picked path works only once");
    }

    #[test]
    fn a_folder_made_for_files_takes_new_ones_and_nothing_else() {
        let dir = std::env::temp_dir().join(format!("tally-folder-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let first = new_folder(&dir, "Survey by Region").unwrap();
        assert_eq!(first, dir.join("Survey by Region"));
        let second = new_folder(&dir, "Survey by Region").unwrap();
        assert_eq!(second, dir.join("Survey by Region (2)"));
        // A name cannot climb out of the folder chosen, or be one Windows refuses.
        assert_eq!(new_folder(&dir, "../a:b?.").unwrap(), dir.join("_a_b_"));
        assert_eq!(new_folder(&dir, " .. ").unwrap(), dir.join("Tally files"));

        let files = Files::default();
        let north = second.join("Survey, North.pdf");
        assert!(!files.may_write(&north), "not until it is made for files");
        files.remember_folder(second.clone());
        assert!(files.may_write(&north) && files.may_write(&second.join("Survey, South.pdf")));
        fs::write(&north, b"%PDF").unwrap();
        assert!(!files.may_write(&north), "never over a file");
        assert!(!files.may_write(&first.join("other.pdf")));
        assert!(!files.may_write(&second.join("..").join("other.pdf")));
        assert!(!files.may_write(&second.join("deeper").join("other.pdf")));
        assert!(!files.may_write(&second));
        let _ = fs::remove_dir_all(dir);
    }

    #[test]
    fn writes_land_whole_and_leave_no_temporary_file() {
        let dir = std::env::temp_dir().join(format!("tally-save-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let path = dir.join("chart.svg");
        fs::write(&path, b"old").unwrap();
        write_atomically(&path, b"<svg/>").unwrap();
        assert_eq!(fs::read(&path).unwrap(), b"<svg/>");
        assert_eq!(fs::read_dir(&dir).unwrap().count(), 1);
        let _ = fs::remove_dir_all(dir);
    }

    #[test]
    fn command_line_yields_only_existing_files() {
        let dir = std::env::temp_dir().join(format!("tally-args-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        fs::write(dir.join("survey.tally"), b"").unwrap();
        let found = paths_from_args(
            [
                "tally",
                "--flag",
                "survey.tally",
                "missing.tally",
                dir.to_str().unwrap(),
            ],
            &dir,
        );
        assert_eq!(found, vec![dir.join("survey.tally")]);
        let _ = fs::remove_dir_all(dir);
    }
}
