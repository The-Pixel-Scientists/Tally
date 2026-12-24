# Updates

Tally checks for a new version once, ten seconds after it starts, and the
interface can ask for a check at any time. The check fetches a signed
manifest from GitHub Releases:

    https://github.com/The-Pixel-Scientists/Tally/releases/latest/download/latest.json

It is the only network call Tally makes. An update is installed only if its
signature matches the public key built into Tally, and only when the user
says so.

## Switching the check off

**For yourself:** in Tally's settings. The choice is kept in
`settings.json` in Tally's config folder as `"checkForUpdates": false`.

**For an organisation:** a policy wins over the user's choice, and the
setting shows as managed.

| System | Policy |
| --- | --- |
| Windows | `DisableUpdateCheck`, a DWORD set to 1, under `HKEY_LOCAL_MACHINE\SOFTWARE\Policies\The Pixel Scientists\Tally` (Group Policy or Intune) |
| macOS | `DisableUpdateCheck` set to true in a configuration profile for the domain `org.thepixelscientists.tally` |
| Linux | `/etc/tally/policy.json` containing `{"disableUpdateCheck": true}` |
| Any | The environment variable `TALLY_DISABLE_UPDATE_CHECK=1` |

## Signing (maintainers)

This is Tally's own signature on its updates. It has nothing to do with the paid
certificates that Windows and macOS look for, and works without them.

A build carries the updater only when `TALLY_UPDATER_PUBKEY` is set while
it compiles. Without it, Tally never checks and says it cannot update
itself, which is right for builds from source.

To set signing up once:

1. On a trusted machine, run `cargo tauri signer generate -w tally-updater.key`
   and choose a password. Keep the private key and password out of the
   repository, in a password manager.
2. Add repository secrets `TAURI_SIGNING_PRIVATE_KEY` (the private key's
   contents) and `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`.
3. Add a repository variable `TALLY_UPDATER_PUBKEY` with the contents of
   `tally-updater.key.pub`. The public key is not secret.
4. The release workflow builds with `bundle.createUpdaterArtifacts` on, and
   uploads each installer's `.sig` file and a `latest.json` to the release.

Losing the private key means installed copies can no longer update
themselves: users would have to download the next version by hand.

## What the interface sees

| Call | Returns |
| --- | --- |
| `invoke("update_status")` | `{ enabled, decided, currentVersion }`; `decided` is `on`, `user`, `policy` or `unavailable` |
| `invoke("set_update_checks", { enabled })` | The new status, or an error when a policy decides or the build has no updater |
| `invoke("check_for_updates")` | `{ version, notes, date }`, or `null` when up to date |
| `invoke("install_update")` | Downloads, checks the signature, installs and restarts |
| Event `update://available` | `{ version, notes, date }`, after the automatic check finds one |
| `invoke("page_shows_update_prompts")` | The page answers `update://available` itself. Until a page calls this, the shell asks with a native dialog (Install and Restart, or Later), so an update is never found and then ignored |

Builds that can update themselves also have **Check for Updates…** in the Help menu (the Tally menu on macOS). It answers in a native dialog: the offer to install, "Tally is up to date", or a plain reason it could not check (switched off, managed by the organisation, or no connection). The updater's own error text goes to the log.

## Installing over an older version

A newer installer upgrades in place; nobody needs to uninstall first.
Projects, recent files and settings live in the user's own folders (the
app data and config folders), never in the install folder, so every
upgrade keeps them.

Version 0.1.1 and earlier were called Tally, not Fairfold Tally. The `.deb` and
`.rpm` replace them, and `windows/hooks.nsh` has the NSIS installer uninstall them
first. The upgrade job checks these three against the published 0.1.1. The other
two need a hand: the DMG puts the new app beside the old, which goes to the Bin,
and the MSI replaces the old one but leaves its shortcuts, because Tauri's MSI
keeps shortcuts through an upgrade, so uninstall that one first.

| Installer | How it upgrades | A running Tally |
| --- | --- | --- |
| NSIS `.exe` (per user) | Installs over the same folder | Asks to close Tally, then `windows/hooks.nsh` stops any engine left from the install folder |
| MSI | Major upgrade, matched by the fixed `upgradeCode` in `tauri.conf.json`. Never change that code: an MSI with a new one installs beside the old version instead of replacing it | Windows Installer's Restart Manager offers to close it |
| DMG | Drag to Applications and choose Replace | macOS refuses while it is open: quit Tally first |
| `.deb`, `.rpm` | The package manager upgrades it | Keeps running the old version until it is restarted |
| AppImage | Replace the file | Keeps running the old version until it is restarted |

In-app updates use the same installers: on Windows the updater stops the
engine, starts the installer quietly and Tally exits; on macOS and Linux it
replaces the app and restarts it.

## Add-ons

Optional parts, such as DuckDB for very large files (#137), are not in the
base install. The interface offers one when a file would benefit, or from
Preferences, and the shell fetches it only when the user agrees:

1. `addons.json` from the running version's release
   (`releases/download/v<version>/addons.json`), so the add-on always
   matches the bundled Python;
2. the archive for this system, `tally-addon-<name>_<version>_<platform>.tar.gz`;
3. its SHA-256 and its signature, made with the updater's key; both must
   match or nothing is installed;
4. unpacked into `<app data>/addons/<name>/<version>/`, refusing links and
   any path outside that folder, and only if its `addon.json` names this
   add-on, this Tally version and this system;
5. the engine restarts and finds it through `TALLY_ADDONS_PATH`.

Copies for older Tally versions are removed once the new one is in. The
"full" installers carry add-ons in `pyembed/addons/<name>/`, so a locked-down
network needs no download. An organisation policy that switches off update
checks also switches off add-on downloads.

There are two add-ons: `duckdb`, and `plugin-room`, the Python that plugins
run in (#38). The second is WebAssembly and the same for every system, so its
one archive ends `_any` and every system's entry in `addons.json` points at
it. scripts/build_plugin_room.py makes it.

## Switching plugins off

Plugins are analyses written by other people. Tally runs each one sealed off
from the computer (docs/PLUGINS.md), and an organisation can still switch
them off for everyone. None is then listed, installed or run, and
Preferences says why.

| System | Policy |
| --- | --- |
| Windows | `DisablePlugins`, a DWORD set to 1, under `HKEY_LOCAL_MACHINE\SOFTWARE\Policies\The Pixel Scientists\Tally` |
| macOS | `DisablePlugins` set to true in a configuration profile for the domain `org.thepixelscientists.tally` |
| Linux | `/etc/tally/policy.json` containing `{"disablePlugins": true}` |
| Any | The environment variable `TALLY_DISABLE_PLUGINS=1` |

Tally reads it when it starts.
