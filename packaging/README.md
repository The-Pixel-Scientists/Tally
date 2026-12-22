# Store listings

Where Tally is listed, what each listing needs, and who sends it (#33). The
installers themselves come from the Installers workflow and a release; see
[src-tauri/UPDATES.md](../src-tauri/UPDATES.md).

| Store | State | Waiting on |
| --- | --- | --- |
| winget (Windows) | Manifests made by a script | A person to send the pull request |
| Homebrew (macOS) | Not started | Notarised builds (#10) |
| Flathub (Linux) | Not started | A decision on its rules for AI-written work |
| GNOME Software, KDE Discover | Done: the .deb and .rpm carry Tally's metainfo | Nothing |

The release itself already carries the software bill of materials
(`sbom-*.cdx.json`), the licence inventory (`licences.json`) and
`SHA256SUMS`.

## winget

`scripts/winget_manifests.py` writes the three manifest files for a
release, taking the per-user NSIS installer's hash from the release's
`SHA256SUMS`:

```sh
python3 scripts/winget_manifests.py --tag v1.0.0 --out winget
```

They go in a pull request to
[microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs), under
`manifests/t/ThePixelScientists/Tally/<version>/`, sent from Aaron's
account like every other push. The manifests follow schema 1.12.0 and were
checked against Microsoft's published schemas for v0.1.1.

winget accepts installers that are not code-signed, but Windows SmartScreen
warns about them until the signing certificate (#10) is in place, so the
first listing is best sent with a signed v1.0.

## Homebrew

Since September 2026, Homebrew disables casks whose app fails macOS
Gatekeeper, so Tally can be listed only once its macOS builds are signed with
a Developer ID and notarised (#10). The cask then needs the two DMGs (Apple
silicon and Intel) with their hashes from `SHA256SUMS`, the app name
`Tally.app`, and `zap` paths for the app's data and log folders under
`~/Library`.

## Flathub

Flathub's [requirements](https://docs.flathub.org/docs/for-app-authors/requirements)
need three things Tally doesn't have yet:

- **Built from source.** Flathub builds the app itself with no network, so
  every Rust crate, npm package and Python wheel has to be listed as a
  source. The .deb can't simply be repackaged.
- **Rules on AI-written work.** Flathub asks for a disclosure of AI-written
  code in the app, doesn't accept AI-written or AI-assisted content in the
  Flathub manifest, and doesn't let AI tools open or answer the submission
  pull request. A person has to write and send that part. Whether to list
  Tally there under those terms is Aaron's call.
- **A verified app ID.** `org.thepixelscientists.tally` has to be proven by a
  token at `https://thepixelscientists.com/.well-known/org.flathub.VerifiedApps.txt`.

What carries over from here once it goes ahead: the metainfo file
(`src-tauri/linux/org.thepixelscientists.tally.metainfo.xml`, which passes
`appstreamcli validate`) and the screenshots in `docs/images/screenshots/`.

## Screenshots

`docs/images/screenshots/` holds the pictures the metainfo points to,
taken from a release build with a made-up example survey of 400 people.
When the app's look changes, take them again at 1440 by 900, keep the
names, and check that the captions in the metainfo still match.
