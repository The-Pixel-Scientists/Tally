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

## Installing over an older version

A newer installer upgrades in place; nobody needs to uninstall first.
Projects, recent files and settings live in the user's own folders (the
app data and config folders), never in the install folder, so every
upgrade keeps them.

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
