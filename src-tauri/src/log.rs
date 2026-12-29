// SPDX-License-Identifier: AGPL-3.0-or-later
//! The shell's log file, so a person has something to send with a bug
//! report (#147). An installed app has no console, so stderr alone is lost.
//!
//! Lines go to `tally.log` in the app's log folder, each with a UTC time,
//! and to stderr as before. The previous run's file is kept as
//! `tally.1.log`, and a run that writes past [`MAX_BYTES`] starts a fresh
//! file the same way. Any run of 64 hex characters, the shape of the engine
//! token, is masked before it is written.

use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::{Mutex, OnceLock};
use std::time::{SystemTime, UNIX_EPOCH};

use tauri::{AppHandle, Manager, Runtime};

pub const FILE_NAME: &str = "tally.log";
pub const PREVIOUS_NAME: &str = "tally.1.log";
pub const MAX_BYTES: u64 = 10 * 1024 * 1024;

struct Writer {
    dir: PathBuf,
    file: File,
    written: u64,
}

impl Writer {
    fn open(dir: &Path) -> std::io::Result<Self> {
        fs::create_dir_all(dir)?;
        let current = dir.join(FILE_NAME);
        if current.exists() {
            fs::rename(&current, dir.join(PREVIOUS_NAME))?;
        }
        let file = OpenOptions::new()
            .create(true)
            .append(true)
            .open(&current)?;
        Ok(Self {
            dir: dir.to_path_buf(),
            file,
            written: 0,
        })
    }

    fn write(&mut self, line: &str) {
        if self.written + line.len() as u64 > MAX_BYTES {
            if let Ok(fresh) = Self::open(&self.dir) {
                *self = fresh;
            }
        }
        if self.file.write_all(line.as_bytes()).is_ok() {
            self.written += line.len() as u64;
        }
    }
}

static WRITER: OnceLock<Mutex<Writer>> = OnceLock::new();

/// Starts the log in `dir`. Until this runs, and if it fails, lines go only
/// to stderr.
pub fn init(dir: &Path) -> std::io::Result<()> {
    let writer = Writer::open(dir)?;
    let _ = WRITER.set(Mutex::new(writer));
    Ok(())
}

/// Starts the log in the app's log folder.
pub fn init_for<R: Runtime>(app: &AppHandle<R>) {
    match app.path().app_log_dir() {
        Ok(dir) => {
            if let Err(e) = init(&dir) {
                eprintln!("tally: could not start the log in {}: {e}", dir.display());
            }
        }
        Err(e) => eprintln!("tally: no log folder: {e}"),
    }
}

/// Writes one line, from `source` ("shell" or "engine").
pub fn line(source: &str, message: &str) {
    let text = format!("{} [{source}] {}\n", now_utc(), mask_tokens(message));
    eprint!("{text}");
    if let Some(writer) = WRITER.get() {
        writer
            .lock()
            .unwrap_or_else(|p| p.into_inner())
            .write(&text);
    }
}

/// Writes a line from the shell.
pub fn shell(message: impl AsRef<str>) {
    line("shell", message.as_ref());
}

/// Replaces every run of exactly 64 hex characters with `[token]`.
pub fn mask_tokens(text: &str) -> String {
    let bytes = text.as_bytes();
    let mut out = String::with_capacity(text.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i].is_ascii_hexdigit() {
            let start = i;
            while i < bytes.len() && bytes[i].is_ascii_hexdigit() {
                i += 1;
            }
            if i - start == 64 {
                out.push_str("[token]");
            } else {
                out.push_str(&text[start..i]);
            }
        } else {
            let ch = text[i..].chars().next().expect("inside the string");
            out.push(ch);
            i += ch.len_utf8();
        }
    }
    out
}

/// The time now in UTC, as `2026-12-20T22:01:05Z`.
pub fn now_utc() -> String {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    format_utc(secs)
}

fn format_utc(secs: u64) -> String {
    let days = (secs / 86_400) as i64;
    let rem = secs % 86_400;
    // Howard Hinnant's civil_from_days.
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1_460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = yoe + era * 400 + i64::from(month <= 2);
    format!(
        "{year:04}-{month:02}-{day:02}T{:02}:{:02}:{:02}Z",
        rem / 3_600,
        rem % 3_600 / 60,
        rem % 60
    )
}

/// The folder holding the log files, for a bug report form.
#[tauri::command]
pub fn log_folder<R: Runtime>(app: AppHandle<R>) -> Option<PathBuf> {
    app.path().app_log_dir().ok()
}

/// Opens the log folder in the system's file manager.
pub fn open_folder<R: Runtime>(app: &AppHandle<R>) {
    let Ok(dir) = app.path().app_log_dir() else {
        return;
    };
    let _ = fs::create_dir_all(&dir);
    if let Err(e) = open_with_system(&dir) {
        shell(format!("could not open {}: {e}", dir.display()));
    }
}

/// Hands a folder or a file to the system, which opens it in the program it
/// keeps for that kind.
pub(crate) fn open_with_system(path: &Path) -> std::io::Result<()> {
    #[cfg(windows)]
    let mut command = {
        use std::os::windows::process::CommandExt;
        let mut c = Command::new("explorer");
        // In quotes whatever it is called: Explorer takes a bare comma for the end of the path.
        c.raw_arg(format!("\"{}\"", path.display()));
        c
    };
    #[cfg(not(windows))]
    let mut command = {
        let program = if cfg!(target_os = "macos") {
            "open"
        } else {
            "xdg-open"
        };
        let mut c = Command::new(program);
        c.arg(path);
        c
    };
    command.spawn().map(|_| ())
}

/// Opens the log folder, for the interface's bug report form.
#[tauri::command]
pub fn open_log_folder<R: Runtime>(app: AppHandle<R>) {
    open_folder(&app);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tokens_are_masked_and_other_hex_kept() {
        let token = "ab".repeat(32);
        let text = format!("GET /health token={token} id=deadbeef");
        assert_eq!(mask_tokens(&text), "GET /health token=[token] id=deadbeef");
        let longer = "a".repeat(65);
        assert_eq!(mask_tokens(&longer), longer);
        assert_eq!(mask_tokens("naïve café"), "naïve café");
    }

    #[test]
    fn times_are_utc() {
        assert_eq!(format_utc(0), "1970-01-01T00:00:00Z");
        assert_eq!(format_utc(1_798_495_265), "2026-12-28T22:01:05Z");
        assert_eq!(format_utc(951_782_400), "2000-02-29T00:00:00Z");
    }

    #[test]
    fn a_new_run_keeps_the_last_one_and_large_logs_start_again() {
        let dir = std::env::temp_dir().join(format!("tally-log-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        let mut first = Writer::open(&dir).unwrap();
        first.write("first run\n");
        drop(first);
        let mut second = Writer::open(&dir).unwrap();
        second.write("second run\n");
        assert_eq!(
            fs::read_to_string(dir.join(PREVIOUS_NAME)).unwrap(),
            "first run\n"
        );
        second.written = MAX_BYTES;
        second.write("after the cap\n");
        assert_eq!(
            fs::read_to_string(dir.join(FILE_NAME)).unwrap(),
            "after the cap\n"
        );
        assert_eq!(
            fs::read_to_string(dir.join(PREVIOUS_NAME)).unwrap(),
            "second run\n"
        );
        let _ = fs::remove_dir_all(dir);
    }
}
