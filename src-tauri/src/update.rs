// SPDX-License-Identifier: AGPL-3.0-or-later
//! Signed updates (issue #27).
//!
//! Tally checks GitHub Releases for a signed update manifest. The check is
//! the only network call Tally makes, so it can be switched off two ways:
//!
//! - by the user, with `checkForUpdates: false` in `settings.json` in the
//!   app's config folder (the interface sets it through `set_update_checks`);
//! - by an organisation, which wins over the user:
//!   - Windows: `DisableUpdateCheck` = 1 (DWORD) under
//!     `HKEY_LOCAL_MACHINE\SOFTWARE\Policies\The Pixel Scientists\Tally`;
//!   - macOS: `DisableUpdateCheck` = true in a configuration profile for
//!     `org.thepixelscientists.tally` (read from `/Library/Managed Preferences`);
//!   - Linux: `{"disableUpdateCheck": true}` in `/etc/tally/policy.json`;
//!   - anywhere: the environment variable `TALLY_DISABLE_UPDATE_CHECK=1`.
//!
//! A build carries the updater only when `TALLY_UPDATER_PUBKEY` (the
//! minisign public key from `cargo tauri signer generate`) is set at compile
//! time. Builds without it report updates as unavailable and never call out.

use std::fs;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::time::Duration;

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter, Manager, Runtime};

/// Where the signed manifest lives. `latest` follows the newest release
/// that is not a draft or pre-release.
pub const ENDPOINT: &str =
    "https://github.com/The-Pixel-Scientists/Tally/releases/latest/download/latest.json";

/// The public key the updater checks signatures against, set at build time.
pub const PUBKEY: Option<&str> = option_env!("TALLY_UPDATER_PUBKEY");

/// Emitted to every window with an [`UpdateInfo`] when a check finds one.
pub const AVAILABLE_EVENT: &str = "update://available";

/// How long after launch the automatic check waits, so it never slows the
/// first window.
const FIRST_CHECK_DELAY: Duration = Duration::from_secs(10);

#[derive(Clone, Debug, Default, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase")]
pub struct Settings {
    /// `None` means the user never chose, which counts as on.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub check_for_updates: Option<bool>,
}

impl Settings {
    pub fn load(file: &Path) -> Self {
        fs::read(file)
            .ok()
            .and_then(|b| serde_json::from_slice(&b).ok())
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

/// Who, if anyone, has switched the check off.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Decided {
    /// Checks run.
    On,
    /// The user switched them off.
    User,
    /// An organisation policy switched them off; the user cannot change it.
    Policy,
    /// This build has no updater (no public key compiled in).
    Unavailable,
}

/// What the interface shows in its settings.
#[derive(Clone, Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpdateStatus {
    pub enabled: bool,
    pub decided: Decided,
    pub current_version: String,
}

#[derive(Clone, Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct UpdateInfo {
    pub version: String,
    pub notes: Option<String>,
    pub date: Option<String>,
}

/// Puts the rules together: no updater beats everything, then policy, then
/// the user's choice, which defaults to on.
pub fn decide(has_updater: bool, policy_off: bool, user: Option<bool>) -> Decided {
    if !has_updater {
        Decided::Unavailable
    } else if policy_off {
        Decided::Policy
    } else if user == Some(false) {
        Decided::User
    } else {
        Decided::On
    }
}

/// True when an organisation policy, or the environment, switches checks off.
pub fn policy_disables() -> bool {
    if std::env::var_os("TALLY_DISABLE_UPDATE_CHECK").is_some_and(|v| v != "0" && !v.is_empty()) {
        return true;
    }
    system_policy_disables()
}

#[cfg(windows)]
fn system_policy_disables() -> bool {
    use winreg::enums::HKEY_LOCAL_MACHINE;
    winreg::RegKey::predef(HKEY_LOCAL_MACHINE)
        .open_subkey(r"SOFTWARE\Policies\The Pixel Scientists\Tally")
        .and_then(|key| key.get_value::<u32, _>("DisableUpdateCheck"))
        .is_ok_and(|v| v != 0)
}

#[cfg(target_os = "macos")]
fn system_policy_disables() -> bool {
    let file = Path::new("/Library/Managed Preferences/org.thepixelscientists.tally.plist");
    plist::Value::from_file(file)
        .ok()
        .and_then(|v| v.as_dictionary()?.get("DisableUpdateCheck")?.as_boolean())
        .unwrap_or(false)
}

#[cfg(all(unix, not(target_os = "macos")))]
fn system_policy_disables() -> bool {
    linux_policy_disables(Path::new("/etc/tally/policy.json"))
}

#[cfg_attr(not(all(unix, not(target_os = "macos"))), allow(dead_code))]
fn linux_policy_disables(file: &Path) -> bool {
    #[derive(Deserialize)]
    #[serde(rename_all = "camelCase")]
    struct Policy {
        #[serde(default)]
        disable_update_check: bool,
    }
    fs::read(file)
        .ok()
        .and_then(|b| serde_json::from_slice::<Policy>(&b).ok())
        .is_some_and(|p| p.disable_update_check)
}

/// The shell's update state, managed by Tauri.
pub struct Updates {
    /// Set once the page says it shows its own update prompt; until then
    /// the shell asks with a native dialog, so an update is never missed.
    page_prompts: AtomicBool,
    settings: Mutex<Settings>,
    file: Option<PathBuf>,
    policy_off: bool,
}

impl Updates {
    pub fn load<R: Runtime>(app: &AppHandle<R>) -> Self {
        let file = app
            .path()
            .app_config_dir()
            .ok()
            .map(|d| d.join("settings.json"));
        let settings = file.as_deref().map(Settings::load).unwrap_or_default();
        Self {
            page_prompts: AtomicBool::new(false),
            settings: Mutex::new(settings),
            file,
            policy_off: policy_disables(),
        }
    }

    /// Whether the network may be used at all, ignoring the user's own
    /// update switch: an organisation policy or a build with no key stops
    /// add-on downloads too.
    pub fn decided_any(&self) -> Decided {
        decide(PUBKEY.is_some(), self.policy_off, None)
    }

    fn decided(&self) -> Decided {
        let user = self.settings.lock().ok().and_then(|s| s.check_for_updates);
        decide(PUBKEY.is_some(), self.policy_off, user)
    }

    fn status<R: Runtime>(&self, app: &AppHandle<R>) -> UpdateStatus {
        let decided = self.decided();
        UpdateStatus {
            enabled: decided == Decided::On,
            decided,
            current_version: app.package_info().version.to_string(),
        }
    }
}

/// Adds the updater plugin to a build that carries a public key.
pub fn plugin<R: Runtime>() -> Option<tauri::plugin::TauriPlugin<R, tauri_plugin_updater::Config>> {
    Some(tauri_plugin_updater::Builder::new().pubkey(PUBKEY?).build())
}

fn updater<R: Runtime>(app: &AppHandle<R>) -> Result<tauri_plugin_updater::Updater, String> {
    use tauri_plugin_updater::UpdaterExt;
    let endpoint = ENDPOINT.parse().map_err(|e| format!("{e}"))?;
    let handle = app.clone();
    app.updater_builder()
        // On Windows the installer starts and Tally exits at once. Stop the
        // engine first, so the installer finds no files of the bundled
        // Python held open.
        .on_before_exit(move || {
            if let Some(supervisor) = handle.try_state::<crate::engine::Supervisor>() {
                supervisor.shutdown();
            }
        })
        .endpoints(vec![endpoint])
        .map_err(|e| e.to_string())?
        .build()
        .map_err(|e| e.to_string())
}

/// Checks once, a little after launch, if checks are on.
pub fn check_after_launch<R: Runtime>(app: &AppHandle<R>) {
    if app.state::<Updates>().decided() != Decided::On {
        return;
    }
    let app = app.clone();
    let _ = std::thread::Builder::new()
        .name("update-check".into())
        .spawn(move || {
            std::thread::sleep(FIRST_CHECK_DELAY);
            match tauri::async_runtime::block_on(check(&app)) {
                Ok(Some(info)) => {
                    let _ = app.emit(AVAILABLE_EVENT, info.clone());
                    if !app.state::<Updates>().page_prompts.load(Ordering::Relaxed) {
                        offer(&app, &info);
                    }
                }
                Ok(None) => {}
                Err(e) => crate::log::shell(format!("update check failed: {e}")),
            }
        });
}

async fn check<R: Runtime>(app: &AppHandle<R>) -> Result<Option<UpdateInfo>, String> {
    let update = updater(app)?.check().await.map_err(|e| plain(&e))?;
    Ok(update.map(|u| UpdateInfo {
        version: u.version.clone(),
        notes: u.body.clone(),
        date: u.date.map(|d| d.to_string()),
    }))
}

/// Says what went wrong in words a person can act on. The updater's own
/// messages ("Could not fetch a valid release JSON from the remote") stay
/// in the log.
fn plain(error: &tauri_plugin_updater::Error) -> String {
    use tauri_plugin_updater::Error;
    crate::log::shell(format!("update check: {error}"));
    match error {
        Error::ReleaseNotFound | Error::Network(_) | Error::Reqwest(_) => {
            "Tally could not reach its update server. Check your internet connection and try again later.".into()
        }
        _ => format!("Tally could not check for updates: {error}"),
    }
}

/// Asks, in a native dialog, whether to install `info` now.
pub fn offer<R: Runtime>(app: &AppHandle<R>, info: &UpdateInfo) {
    use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};
    let current = app.package_info().version.to_string();
    let handle = app.clone();
    app.dialog()
        .message(format!(
            "Tally {} is available. You have {current}.\n\nInstalling it restarts Tally. Save your work first.",
            info.version
        ))
        .title("Update available")
        .kind(MessageDialogKind::Info)
        .buttons(MessageDialogButtons::OkCancelCustom(
            "Install and Restart".into(),
            "Later".into(),
        ))
        .show(move |install| {
            if install {
                tauri::async_runtime::spawn(async move {
                    if let Err(e) = install_update(handle.clone()).await {
                        crate::log::shell(format!("update install failed: {e}"));
                        tell(&handle, "Tally could not install the update", &e);
                    }
                });
            }
        });
}

fn tell<R: Runtime>(app: &AppHandle<R>, title: &str, text: &str) {
    use tauri_plugin_dialog::{DialogExt, MessageDialogKind};
    app.dialog()
        .message(text)
        .title(title)
        .kind(MessageDialogKind::Info)
        .show(|_| {});
}

/// Help > Check for Updates (the app menu on macOS): checks now and answers
/// in a native dialog.
pub fn check_from_menu<R: Runtime>(app: &AppHandle<R>) {
    let app = app.clone();
    tauri::async_runtime::spawn(async move {
        match check_for_updates(app.clone()).await {
            Ok(Some(info)) => offer(&app, &info),
            Ok(None) => tell(
                &app,
                "Tally is up to date",
                &format!(
                    "Tally {} is the latest version.",
                    app.package_info().version
                ),
            ),
            Err(e) => tell(&app, "Could not check for updates", &e),
        }
    });
}

/// The page says it shows its own prompt on `update://available`, so the
/// shell stops showing its native one.
#[tauri::command]
pub fn page_shows_update_prompts(updates: tauri::State<'_, Updates>) {
    updates.page_prompts.store(true, Ordering::Relaxed);
}

/// Whether checks are on, who decided, and the running version.
#[tauri::command]
pub fn update_status<R: Runtime>(
    app: AppHandle<R>,
    updates: tauri::State<'_, Updates>,
) -> UpdateStatus {
    updates.status(&app)
}

/// The user's switch. Refused while a policy decides or the build has no
/// updater.
#[tauri::command]
pub fn set_update_checks<R: Runtime>(
    app: AppHandle<R>,
    updates: tauri::State<'_, Updates>,
    enabled: bool,
) -> Result<UpdateStatus, String> {
    match updates.decided() {
        Decided::Policy => return Err("Your organisation manages update checks.".into()),
        Decided::Unavailable => return Err("This build of Tally cannot update itself.".into()),
        _ => {}
    }
    let mut settings = updates.settings.lock().map_err(|e| e.to_string())?;
    settings.check_for_updates = Some(enabled);
    if let Some(file) = &updates.file {
        settings.save(file).map_err(|e| e.to_string())?;
    }
    drop(settings);
    Ok(updates.status(&app))
}

/// Checks now, for a "Check for updates" button. Returns the update found,
/// or nothing when Tally is up to date.
#[tauri::command]
pub async fn check_for_updates<R: Runtime>(
    app: AppHandle<R>,
) -> Result<Option<UpdateInfo>, String> {
    match app.state::<Updates>().decided() {
        Decided::On => check(&app).await,
        Decided::User => Err("Update checks are switched off in settings.".into()),
        Decided::Policy => Err("Your organisation manages update checks.".into()),
        Decided::Unavailable => Err("This build of Tally cannot update itself.".into()),
    }
}

/// Downloads, verifies and installs the update, then restarts Tally.
#[tauri::command]
pub async fn install_update<R: Runtime>(app: AppHandle<R>) -> Result<(), String> {
    if app.state::<Updates>().decided() != Decided::On {
        return Err("Update checks are off.".into());
    }
    let update = updater(&app)?
        .check()
        .await
        .map_err(|e| e.to_string())?
        .ok_or("Tally is up to date.")?;
    // The signature is checked against the compiled-in key before install.
    update
        .download_and_install(|_, _| {}, || {})
        .await
        .map_err(|e| e.to_string())?;
    app.restart()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rules_in_order() {
        assert_eq!(decide(false, false, Some(true)), Decided::Unavailable);
        assert_eq!(decide(true, true, Some(true)), Decided::Policy);
        assert_eq!(decide(true, false, Some(false)), Decided::User);
        assert_eq!(decide(true, false, None), Decided::On);
        assert_eq!(decide(true, false, Some(true)), Decided::On);
    }

    #[test]
    fn settings_round_trip_and_default_to_unset() {
        let dir = std::env::temp_dir().join(format!("tally-settings-{}", std::process::id()));
        let file = dir.join("settings.json");
        assert_eq!(Settings::load(&file), Settings::default());
        let s = Settings {
            check_for_updates: Some(false),
        };
        s.save(&file).unwrap();
        assert_eq!(Settings::load(&file), s);
        assert!(fs::read_to_string(&file)
            .unwrap()
            .contains("checkForUpdates"));
        let _ = fs::remove_dir_all(dir);
    }

    #[test]
    fn linux_policy_file() {
        let dir = std::env::temp_dir().join(format!("tally-policy-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let file = dir.join("policy.json");
        assert!(!linux_policy_disables(&file));
        fs::write(&file, br#"{"disableUpdateCheck": true}"#).unwrap();
        assert!(linux_policy_disables(&file));
        fs::write(&file, br#"{"disableUpdateCheck": false}"#).unwrap();
        assert!(!linux_policy_disables(&file));
        fs::write(&file, b"nonsense").unwrap();
        assert!(!linux_policy_disables(&file));
        let _ = fs::remove_dir_all(dir);
    }

    #[test]
    fn endpoint_is_https_on_this_repository() {
        assert!(ENDPOINT.starts_with("https://github.com/The-Pixel-Scientists/Tally/"));
    }
}
