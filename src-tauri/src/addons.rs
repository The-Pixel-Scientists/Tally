// SPDX-License-Identifier: AGPL-3.0-or-later
//! Optional add-ons, fetched only when the user asks (issue #137).
//!
//! There are two: DuckDB, for very large files, and `plugin-room`, the
//! Python that plugins run in (#38). An add-on is a signed
//! `.tar.gz` built for one Tally version and one platform, listed in the
//! `addons.json` of that version's GitHub release. The shell:
//!
//! 1. fetches `addons.json` from the running version's release;
//! 2. downloads the archive for this platform;
//! 3. checks its SHA-256 and its minisign signature against the key the
//!    updater uses, and refuses it if either fails;
//! 4. unpacks it into `<app data>/addons/<name>/<tally version>/`, refusing
//!    any path outside that folder, and checks its `addon.json`;
//! 5. restarts the engine, which finds it through `TALLY_ADDONS_PATH`.
//!
//! The "full" installers carry the same files in `pyembed/addons/<name>/`,
//! so nothing has to be fetched on a locked-down network. A policy that
//! switches off update checks also switches off add-on downloads.

use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use tauri::{AppHandle, Emitter, Manager, Runtime};

use crate::update::{Decided, Updates};

/// The add-ons Tally knows. Nothing else can be installed.
pub const KNOWN: &[&str] = &["duckdb", "plugin-room"];

/// Emitted with an [`AddonProgress`] while an add-on downloads.
pub const PROGRESS_EVENT: &str = "addon://progress";

/// Largest archive accepted, well above the 38 MB of DuckDB's universal macOS
/// wheel and what the plugins' Python and its libraries come to.
const MAX_ARCHIVE: u64 = 256 * 1024 * 1024;

/// This build's platform, as add-on archives name it.
pub fn platform() -> &'static str {
    match (std::env::consts::OS, std::env::consts::ARCH) {
        ("windows", "x86_64") => "windows-x86_64",
        ("macos", "aarch64") => "darwin-aarch64",
        ("macos", "x86_64") => "darwin-x86_64",
        ("linux", "x86_64") => "linux-x86_64",
        _ => "unsupported",
    }
}

pub fn manifest_url(tally_version: &str) -> String {
    format!(
        "https://github.com/The-Pixel-Scientists/Tally/releases/download/v{tally_version}/addons.json"
    )
}

#[derive(Debug, Deserialize)]
pub struct Entry {
    pub version: String,
    pub platforms: std::collections::HashMap<String, Download>,
}

#[derive(Debug, Deserialize)]
pub struct Download {
    pub url: String,
    pub signature: String,
    pub sha256: String,
}

/// The `addon.json` inside every archive.
#[derive(Debug, Deserialize, PartialEq, Eq)]
pub struct AddonInfo {
    pub name: String,
    pub version: String,
    pub tally: String,
    pub platform: String,
}

#[derive(Clone, Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct AddonStatus {
    pub name: String,
    /// Present, either downloaded or from a full installer.
    pub installed: bool,
    /// Came with the installer, so it cannot be removed here.
    pub bundled: bool,
    pub version: Option<String>,
    /// Whether "Install" can be offered.
    pub can_download: bool,
    /// Why not, in words for the interface, when it cannot.
    pub reason: Option<String>,
}

#[derive(Clone, Debug, Serialize)]
pub struct AddonProgress {
    pub name: String,
    pub received: u64,
    pub total: Option<u64>,
}

/// Where a downloaded add-on lives for this Tally version.
pub fn user_dir(data_dir: &Path, name: &str, tally_version: &str) -> PathBuf {
    data_dir.join("addons").join(name).join(tally_version)
}

/// Where a full installer puts an add-on.
pub fn bundled_dir(resources: &Path, name: &str) -> PathBuf {
    resources.join("pyembed").join("addons").join(name)
}

/// Every folder the engine should look in, whether it exists yet or not:
/// the value of `TALLY_ADDONS_PATH`.
pub fn search_path<R: Runtime>(app: &AppHandle<R>) -> Vec<PathBuf> {
    let version = app.package_info().version.to_string();
    let data = app.path().app_data_dir().ok();
    let resources = app.path().resource_dir().ok();
    KNOWN
        .iter()
        .flat_map(|name| {
            [
                data.as_deref().map(|d| user_dir(d, name, &version)),
                resources.as_deref().map(|r| bundled_dir(r, name)),
            ]
        })
        .flatten()
        .collect()
}

/// Checks the archive's SHA-256 (lowercase hex) and its minisign signature.
/// `pubkey` and `signature` are base64 of the minisign text files, as Tauri
/// writes them.
pub fn verify(bytes: &[u8], sha256_hex: &str, signature: &str, pubkey: &str) -> Result<(), String> {
    let digest = Sha256::digest(bytes);
    let actual: String = digest.iter().map(|b| format!("{b:02x}")).collect();
    if !actual.eq_ignore_ascii_case(sha256_hex.trim()) {
        return Err("The download does not match its recorded checksum.".into());
    }
    let key = minisign_verify::PublicKey::decode(&decode_b64_text(pubkey)?)
        .map_err(|e| format!("The add-on key is not valid: {e}"))?;
    let sig = minisign_verify::Signature::decode(&decode_b64_text(signature)?)
        .map_err(|e| format!("The add-on signature is not valid: {e}"))?;
    key.verify(bytes, &sig, false)
        .map_err(|_| "The add-on's signature does not match Tally's key.".to_string())
}

fn decode_b64_text(value: &str) -> Result<String, String> {
    use base64::Engine;
    let bytes = base64::engine::general_purpose::STANDARD
        .decode(value.trim())
        .map_err(|e| format!("not base64: {e}"))?;
    String::from_utf8(bytes).map_err(|e| e.to_string())
}

/// Unpacks a verified archive into `dest`, through a folder beside it so a
/// half-written add-on is never seen. Refuses entries that would land
/// outside, links, and an `addon.json` that does not match.
pub fn unpack(bytes: &[u8], dest: &Path, expect: &AddonInfo) -> Result<(), String> {
    let parent = dest.parent().ok_or("no parent folder")?;
    fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    let staging = parent.join(format!(
        ".incoming-{}",
        dest.file_name().and_then(|n| n.to_str()).unwrap_or("addon")
    ));
    let _ = fs::remove_dir_all(&staging);
    fs::create_dir_all(&staging).map_err(|e| e.to_string())?;

    let result = (|| {
        let mut archive = tar::Archive::new(flate2::read::GzDecoder::new(bytes));
        for entry in archive.entries().map_err(|e| e.to_string())? {
            let mut entry = entry.map_err(|e| e.to_string())?;
            let kind = entry.header().entry_type();
            if !(kind.is_file() || kind.is_dir()) {
                return Err(format!(
                    "The add-on holds something other than files: {}",
                    entry
                        .path()
                        .map(|p| p.display().to_string())
                        .unwrap_or_default()
                ));
            }
            // unpack_in refuses any path that would leave `staging`.
            if !entry.unpack_in(&staging).map_err(|e| e.to_string())? {
                return Err("The add-on tried to write outside its folder.".into());
            }
        }
        let mut info = String::new();
        fs::File::open(staging.join("addon.json"))
            .and_then(|mut f| f.read_to_string(&mut info))
            .map_err(|_| "The add-on has no addon.json.".to_string())?;
        let info: AddonInfo = serde_json::from_str(&info).map_err(|e| e.to_string())?;
        if info.name != expect.name
            || info.tally != expect.tally
            // "any" is for files that are the same everywhere, such as WebAssembly.
            || (info.platform != expect.platform && info.platform != "any")
        {
            return Err(format!(
                "The add-on is for {} {} on {}, not this Tally.",
                info.name, info.tally, info.platform
            ));
        }
        Ok(())
    })();

    if let Err(e) = result {
        let _ = fs::remove_dir_all(&staging);
        return Err(e);
    }
    let _ = fs::remove_dir_all(dest);
    fs::rename(&staging, dest).map_err(|e| e.to_string())
}

/// Deletes downloaded copies made for other Tally versions.
fn remove_other_versions(data_dir: &Path, name: &str, keep: &str) {
    let Ok(entries) = fs::read_dir(data_dir.join("addons").join(name)) else {
        return;
    };
    for entry in entries.flatten() {
        if entry.file_name() != keep {
            let _ = fs::remove_dir_all(entry.path());
        }
    }
}

fn read_info(dir: &Path) -> Option<AddonInfo> {
    serde_json::from_slice(&fs::read(dir.join("addon.json")).ok()?).ok()
}

fn check_name(name: &str) -> Result<(), String> {
    if KNOWN.contains(&name) {
        Ok(())
    } else {
        Err(format!("Tally has no add-on called {name}."))
    }
}

/// Why downloading is not possible here, if it is not.
fn download_blocked<R: Runtime>(app: &AppHandle<R>) -> Option<String> {
    if platform() == "unsupported" {
        return Some("Add-ons are not built for this system.".into());
    }
    match app.state::<Updates>().decided_any() {
        Decided::Policy => Some("Your organisation has switched off downloads.".into()),
        Decided::Unavailable => Some("This build of Tally cannot download add-ons.".into()),
        _ => None,
    }
}

fn restart_engine<R: Runtime>(app: &AppHandle<R>) {
    if let Some(supervisor) = app.try_state::<crate::engine::Supervisor>() {
        supervisor.cancel();
    }
}

/// Whether an add-on is present and whether it can be fetched.
#[tauri::command]
pub fn addon_status<R: Runtime>(app: AppHandle<R>, name: String) -> Result<AddonStatus, String> {
    check_name(&name)?;
    let version = app.package_info().version.to_string();
    let bundled = app
        .path()
        .resource_dir()
        .ok()
        .map(|r| bundled_dir(&r, &name))
        .filter(|d| d.is_dir());
    let downloaded = app
        .path()
        .app_data_dir()
        .ok()
        .map(|d| user_dir(&d, &name, &version))
        .filter(|d| d.is_dir());
    let found = bundled.as_deref().or(downloaded.as_deref());
    let reason = download_blocked(&app);
    Ok(AddonStatus {
        name,
        installed: found.is_some(),
        bundled: bundled.is_some(),
        version: found.and_then(read_info).map(|i| i.version),
        can_download: reason.is_none() && bundled.is_none(),
        reason,
    })
}

/// Fetches, verifies and installs an add-on, then restarts the engine.
#[tauri::command]
pub async fn install_addon<R: Runtime>(
    app: AppHandle<R>,
    name: String,
) -> Result<AddonStatus, String> {
    check_name(&name)?;
    if let Some(reason) = download_blocked(&app) {
        return Err(reason);
    }
    let pubkey = crate::update::PUBKEY.ok_or("This build of Tally cannot download add-ons.")?;
    let version = app.package_info().version.to_string();
    let data = app.path().app_data_dir().map_err(|e| e.to_string())?;

    let client = reqwest::Client::new();
    let manifest: std::collections::HashMap<String, Entry> = client
        .get(manifest_url(&version))
        .send()
        .await
        .and_then(|r| r.error_for_status())
        .map_err(|e| format!("Could not reach the add-on list: {e}"))?
        .json()
        .await
        .map_err(|e| format!("The add-on list could not be read: {e}"))?;
    let entry = manifest
        .get(&name)
        .ok_or_else(|| format!("No {name} add-on was released for Tally {version}."))?;
    let download = entry
        .platforms
        .get(platform())
        .ok_or_else(|| format!("No {name} add-on was built for {}.", platform()))?;
    if !download
        .url
        .starts_with("https://github.com/The-Pixel-Scientists/Tally/releases/download/")
    {
        return Err("The add-on list points somewhere other than Tally's releases.".into());
    }

    let mut response = client
        .get(&download.url)
        .send()
        .await
        .and_then(|r| r.error_for_status())
        .map_err(|e| format!("The download failed: {e}"))?;
    let total = response.content_length();
    if total.is_some_and(|t| t > MAX_ARCHIVE) {
        return Err("The add-on is larger than Tally allows.".into());
    }
    let mut bytes = Vec::with_capacity(total.unwrap_or(0) as usize);
    while let Some(chunk) = response
        .chunk()
        .await
        .map_err(|e| format!("The download failed: {e}"))?
    {
        bytes.extend_from_slice(&chunk);
        if bytes.len() as u64 > MAX_ARCHIVE {
            return Err("The add-on is larger than Tally allows.".into());
        }
        let _ = app.emit(
            PROGRESS_EVENT,
            AddonProgress {
                name: name.clone(),
                received: bytes.len() as u64,
                total,
            },
        );
    }

    verify(&bytes, &download.sha256, &download.signature, pubkey)?;
    let dest = user_dir(&data, &name, &version);
    let expect = AddonInfo {
        name: name.clone(),
        version: entry.version.clone(),
        tally: version.clone(),
        platform: platform().into(),
    };
    tauri::async_runtime::spawn_blocking(move || unpack(&bytes, &dest, &expect))
        .await
        .map_err(|e| e.to_string())??;
    remove_other_versions(&data, &name, &version);
    restart_engine(&app);
    addon_status(app, name)
}

/// Removes a downloaded add-on and restarts the engine. A bundled one stays.
#[tauri::command]
pub fn remove_addon<R: Runtime>(app: AppHandle<R>, name: String) -> Result<AddonStatus, String> {
    check_name(&name)?;
    let data = app.path().app_data_dir().map_err(|e| e.to_string())?;
    let dir = data.join("addons").join(&name);
    if dir.exists() {
        fs::remove_dir_all(&dir).map_err(|e| e.to_string())?;
    }
    restart_engine(&app);
    addon_status(app, name)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    // A minisign key pair made for these tests only.
    fn keypair() -> (minisign::KeyPair, String) {
        let kp = minisign::KeyPair::generate_unencrypted_keypair(minisign::KeyAlgorithm::Ed25519)
            .unwrap();
        let pk_text = kp.pk.to_box().unwrap().to_string();
        use base64::Engine;
        let pk_b64 = base64::engine::general_purpose::STANDARD.encode(pk_text);
        (kp, pk_b64)
    }

    fn sign(kp: &minisign::KeyPair, data: &[u8]) -> String {
        let sig = minisign::sign(None, &kp.sk, std::io::Cursor::new(data), None, None).unwrap();
        use base64::Engine;
        base64::engine::general_purpose::STANDARD.encode(sig.to_string())
    }

    fn sha(data: &[u8]) -> String {
        Sha256::digest(data)
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect()
    }

    fn archive(files: &[(&str, &[u8])]) -> Vec<u8> {
        let mut gz = flate2::write::GzEncoder::new(Vec::new(), flate2::Compression::fast());
        {
            let mut tar = tar::Builder::new(&mut gz);
            for (path, data) in files {
                let mut h = tar::Header::new_gnu();
                h.set_size(data.len() as u64);
                h.set_mode(0o644);
                h.set_entry_type(tar::EntryType::Regular);
                // set_path refuses "..", so write the name directly for the
                // escape test.
                let name: &mut [u8] = h.as_old_mut().name.as_mut();
                name[..path.len()].copy_from_slice(path.as_bytes());
                h.set_cksum();
                tar.append(&h, *data).unwrap();
            }
            tar.finish().unwrap();
        }
        gz.flush().unwrap();
        gz.finish().unwrap()
    }

    fn info_json(tally: &str, platform: &str) -> Vec<u8> {
        format!(
            r#"{{"name":"duckdb","version":"2.0.1","tally":"{tally}","python":"3.12","platform":"{platform}"}}"#
        )
        .into_bytes()
    }

    fn expect() -> AddonInfo {
        AddonInfo {
            name: "duckdb".into(),
            version: "2.0.1".into(),
            tally: "0.1.0".into(),
            platform: "linux-x86_64".into(),
        }
    }

    fn temp(tag: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("tally-addon-{tag}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        d
    }

    #[test]
    fn a_signed_archive_with_the_right_hash_passes() {
        let (kp, pk) = keypair();
        let data = archive(&[("addon.json", &info_json("0.1.0", "linux-x86_64"))]);
        assert!(verify(&data, &sha(&data), &sign(&kp, &data), &pk).is_ok());
    }

    #[test]
    fn a_wrong_hash_or_signature_or_key_fails() {
        let (kp, pk) = keypair();
        let (other, other_pk) = keypair();
        let data = archive(&[("addon.json", b"{}")]);
        let sig = sign(&kp, &data);
        assert!(verify(&data, &"0".repeat(64), &sig, &pk).is_err());
        assert!(verify(&data, &sha(&data), &sign(&other, &data), &pk).is_err());
        assert!(verify(&data, &sha(&data), &sig, &other_pk).is_err());
        let mut tampered = data.clone();
        *tampered.last_mut().unwrap() ^= 1;
        assert!(verify(&tampered, &sha(&tampered), &sig, &pk).is_err());
    }

    #[test]
    fn unpacks_a_matching_archive_into_place() {
        let root = temp("ok");
        let dest = root.join("addons/duckdb/0.1.0");
        let data = archive(&[
            ("addon.json", &info_json("0.1.0", "linux-x86_64")),
            ("duckdb/__init__.py", b"VERSION = '2.0.1'\n"),
        ]);
        unpack(&data, &dest, &expect()).unwrap();
        assert!(dest.join("duckdb/__init__.py").is_file());
        assert_eq!(read_info(&dest).unwrap().version, "2.0.1");
        assert!(!root.join("addons/duckdb/.incoming-0.1.0").exists());
        let _ = fs::remove_dir_all(root);
    }

    #[test]
    fn takes_an_archive_made_for_any_platform() {
        let root = temp("any");
        let dest = root.join("addons/duckdb/0.1.0");
        let data = archive(&[("addon.json", &info_json("0.1.0", "any"))]);
        unpack(&data, &dest, &expect()).unwrap();
        assert!(dest.join("addon.json").is_file());
        let other = archive(&[("addon.json", &info_json("0.2.0", "any"))]);
        assert!(unpack(&other, &dest, &expect()).is_err());
        let _ = fs::remove_dir_all(root);
    }

    #[test]
    fn refuses_an_archive_for_another_version_or_platform() {
        let root = temp("mismatch");
        let dest = root.join("addons/duckdb/0.1.0");
        for (tally, plat) in [("0.2.0", "linux-x86_64"), ("0.1.0", "windows-x86_64")] {
            let data = archive(&[("addon.json", &info_json(tally, plat))]);
            assert!(unpack(&data, &dest, &expect()).is_err());
            assert!(!dest.exists());
        }
        let _ = fs::remove_dir_all(root);
    }

    #[test]
    fn refuses_paths_that_climb_out() {
        let root = temp("escape");
        let dest = root.join("addons/duckdb/0.1.0");
        let data = archive(&[
            ("addon.json", &info_json("0.1.0", "linux-x86_64")),
            ("../../../evil.txt", b"no"),
        ]);
        assert!(unpack(&data, &dest, &expect()).is_err());
        assert!(!root.join("evil.txt").exists());
        assert!(!root.join("addons/evil.txt").exists());
        assert!(!dest.exists());
        let _ = fs::remove_dir_all(root);
    }

    /// Checks a file signed by `cargo tauri signer sign`, the tool releases
    /// use. Run with TALLY_TEST_FILE, TALLY_TEST_SIG (the .sig contents) and
    /// TALLY_UPDATER_PUBKEY set; skipped otherwise.
    #[test]
    fn verifies_a_signature_from_the_tauri_signer() {
        let (Ok(file), Ok(sig), Some(pk)) = (
            std::env::var("TALLY_TEST_FILE"),
            std::env::var("TALLY_TEST_SIG"),
            option_env!("TALLY_UPDATER_PUBKEY"),
        ) else {
            return;
        };
        let data = fs::read(file).unwrap();
        verify(&data, &sha(&data), &sig, pk).unwrap();
    }

    #[test]
    fn only_known_addons_and_the_release_url_shape() {
        assert!(check_name("duckdb").is_ok());
        assert!(check_name("plugin-room").is_ok());
        assert!(check_name("../duckdb").is_err());
        assert_eq!(
            manifest_url("0.1.0"),
            "https://github.com/The-Pixel-Scientists/Tally/releases/download/v0.1.0/addons.json"
        );
        assert_ne!(platform(), "");
    }
}
