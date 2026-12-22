// SPDX-License-Identifier: AGPL-3.0-or-later
//! What an organisation has switched off for everyone on this computer.
//!
//! Each switch has one name, such as `DisablePlugins`, read from:
//!
//! - Windows: a DWORD set to 1 under
//!   `HKEY_LOCAL_MACHINE\SOFTWARE\Policies\The Pixel Scientists\Tally`;
//! - macOS: true in a configuration profile for
//!   `org.thepixelscientists.tally` (read from `/Library/Managed Preferences`);
//! - Linux: true in `/etc/tally/policy.json`, with a small first letter:
//!   `{"disablePlugins": true}`;
//! - anywhere: an environment variable, such as `TALLY_DISABLE_PLUGINS=1`.

#[cfg(not(windows))]
use std::path::Path;

/// Whether the policy called `name`, or the environment variable, is on.
pub fn says(name: &str, variable: &str) -> bool {
    std::env::var_os(variable).is_some_and(|v| v != "0" && !v.is_empty()) || system_says(name)
}

/// True when plugins are switched off. The engine is told at launch, and
/// then neither lists, installs nor runs one (#38).
pub fn disables_plugins() -> bool {
    says("DisablePlugins", "TALLY_DISABLE_PLUGINS")
}

#[cfg(windows)]
fn system_says(name: &str) -> bool {
    use winreg::enums::HKEY_LOCAL_MACHINE;
    winreg::RegKey::predef(HKEY_LOCAL_MACHINE)
        .open_subkey(r"SOFTWARE\Policies\The Pixel Scientists\Tally")
        .and_then(|key| key.get_value::<u32, _>(name))
        .is_ok_and(|v| v != 0)
}

#[cfg(target_os = "macos")]
fn system_says(name: &str) -> bool {
    let file = Path::new("/Library/Managed Preferences/org.thepixelscientists.tally.plist");
    plist::Value::from_file(file)
        .ok()
        .and_then(|v| v.as_dictionary()?.get(name)?.as_boolean())
        .unwrap_or(false)
}

#[cfg(all(unix, not(target_os = "macos")))]
fn system_says(name: &str) -> bool {
    file_says(Path::new("/etc/tally/policy.json"), name)
}

/// Reads one switch from Linux's policy file. A file that cannot be read
/// switches nothing off.
#[cfg(all(unix, not(target_os = "macos")))]
fn file_says(file: &Path, name: &str) -> bool {
    let key = name[..1].to_lowercase() + &name[1..];
    std::fs::read(file)
        .ok()
        .and_then(|b| serde_json::from_slice::<serde_json::Value>(&b).ok())
        .is_some_and(|v| v.get(key).and_then(serde_json::Value::as_bool) == Some(true))
}

#[cfg(all(test, unix, not(target_os = "macos")))]
mod tests {
    use super::*;

    #[test]
    fn each_switch_in_the_linux_file_stands_alone() {
        let dir = std::env::temp_dir().join(format!("tally-policy-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let file = dir.join("policy.json");
        let both = || {
            (
                file_says(&file, "DisableUpdateCheck"),
                file_says(&file, "DisablePlugins"),
            )
        };
        assert_eq!(both(), (false, false));
        for (text, expected) in [
            (r#"{"disableUpdateCheck": true}"#, (true, false)),
            (r#"{"disablePlugins": true}"#, (false, true)),
            (
                r#"{"disableUpdateCheck": true, "disablePlugins": true}"#,
                (true, true),
            ),
            (r#"{"disablePlugins": false}"#, (false, false)),
            ("not json", (false, false)),
        ] {
            std::fs::write(&file, text).unwrap();
            assert_eq!(both(), expected, "{text}");
        }
        let _ = std::fs::remove_dir_all(dir);
    }
}
