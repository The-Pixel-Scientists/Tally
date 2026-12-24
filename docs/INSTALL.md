# Installing Fairfold Tally

Download the file for your computer from the
[releases page](https://github.com/The-Pixel-Scientists/Tally/releases). `<version>` stands for
the version number.

| Your computer | File |
| --- | --- |
| Windows 10 or 11 | `Fairfold-Tally_<version>_x64-setup.exe` |
| Mac with an M1 chip or later | `Fairfold-Tally_<version>_aarch64.dmg` |
| Mac with an Intel chip | `Fairfold-Tally_<version>_x64.dmg` |
| Ubuntu or Debian | `Fairfold-Tally_<version>_amd64.deb` |
| Fedora | `Fairfold-Tally-<version>-1.x86_64.rpm` |
| Any other Linux | `Fairfold-Tally_<version>_amd64.AppImage` |

A file with `full` in its name also holds the add-ons, for a computer that is not
online. The `.msi` is for IT teams.

Windows and macOS will warn you the first time, because Tally does not carry a paid
certificate. The warning means they do not know who made the file. It does not mean
they found anything wrong with it. If you would like to be sure of the file first,
[check it](#check-the-file).

## Windows

1. Open the file you downloaded. If the browser says it is not commonly downloaded,
   choose **Keep**.
2. When **Windows protected your PC** appears, choose **More info**, then
   **Run anyway**.
3. Follow the installer. It installs for you alone and does not ask for an
   administrator's password.

You may meet one of these:

- **There is no Run anyway button.** Your organisation has switched it off. Ask your
  IT team to install the `.msi`.
- **Smart App Control blocked the file.** Some Windows 11 computers have Smart App
  Control, which stops programs it does not know and has no button to go ahead.
  Switching it off makes the whole computer less protected, so we don't suggest it
  for the sake of one program. Use Tally on another computer for now.

## Mac

1. Open the `.dmg` and drag **Fairfold Tally** to **Applications**.
2. Open Fairfold Tally. macOS says it could not check it. Choose **Done**, not
   **Move to Bin**.
3. Open **System Settings**, then **Privacy & Security**, and scroll down to
   **Security**. Beside the message about Fairfold Tally, choose **Open Anyway**. The
   button is there for about an hour after step 2.
4. Enter your password, and choose **Open**.

You do this once. Apple's own page on it is
[Open a Mac app from an unknown developer](https://support.apple.com/en-gb/guide/mac-help/mh40616/).

On a Mac that your organisation manages, **Open Anyway** may be missing. Ask your IT
team.

## Linux

- **Ubuntu or Debian:** `sudo apt install ./Fairfold-Tally_<version>_amd64.deb`
- **Fedora:** `sudo dnf install ./Fairfold-Tally-<version>-1.x86_64.rpm`
- **AppImage:** make it executable with `chmod +x`, then open it.

## Updates

Tally checks for a new version when it starts, and asks before it installs one. Each
update carries a signature that Tally checks against the key built into it, so an
update that anyone else made is refused. This is Tally's own check and needs no
certificate. An update installs without the warnings above, unless Smart App Control
is on. The `.deb` and `.rpm` do not update themselves: download the next one.
[Updates](../src-tauri/UPDATES.md) says how to switch the check off.

If you tried version 0.1.1 or earlier, it was called Tally. On Windows and Linux the
new one takes its place. On a Mac, move the old **Tally** from **Applications** to the
Bin. If you installed the `.msi`, uninstall the old one first. Your projects and
settings stay either way.

## Check the file

Each release has a file called `SHA256SUMS`, which lists a fingerprint for every
other file in it. Work out the fingerprint of the file you downloaded and compare:

- **Windows,** in PowerShell: `Get-FileHash .\Fairfold-Tally_<version>_x64-setup.exe`
- **Mac,** in Terminal: `shasum -a 256 Fairfold-Tally_<version>_aarch64.dmg`
- **Linux:** `sha256sum --check --ignore-missing SHA256SUMS`

If they are the same, the file is the one GitHub built from
[the code](https://github.com/The-Pixel-Scientists/Tally). If they are not, delete it
and [tell us](https://github.com/The-Pixel-Scientists/Tally/issues).

---

This guide is licensed under [CC BY 4.0](../LICENSE-docs), as is the rest of `docs/`.
