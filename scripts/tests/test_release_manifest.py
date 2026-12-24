# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for scripts/release_manifest.py. Run: python3 -m unittest discover -s scripts/tests"""

import datetime as dt
import hashlib
import io
import json
import tarfile
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import release_manifest as rm  # noqa: E402

FILES = [
    "Fairfold-Tally_0.1.0_x64-setup.exe",
    "Fairfold-Tally_0.1.0_x64_en-US.msi",
    "Fairfold-Tally_macos-arm64.app.tar.gz",
    "Fairfold-Tally_macos-x64.app.tar.gz",
    "Fairfold-Tally_0.1.0_amd64.AppImage",
]
NOW = dt.datetime(2026, 12, 20, 12, 0, tzinfo=dt.timezone.utc)


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        for name in FILES:
            (self.folder / name).write_bytes(b"x")
            (self.folder / f"{name}.sig").write_text(f"sig-{name}\n")
        # Files that are not updater targets are ignored.
        (self.folder / "Fairfold-Tally_0.1.0_amd64.deb").write_bytes(b"x")
        (self.folder / "Fairfold-Tally_0.1.0_aarch64.dmg").write_bytes(b"x")

    def build(self, tag="v0.1.0"):
        return rm.manifest(self.folder, tag, "The-Pixel-Scientists/Tally", "Notes", NOW)

    def test_every_platform(self):
        data = self.build()
        self.assertEqual(data["version"], "0.1.0")
        self.assertEqual(data["pub_date"], "2026-12-20T12:00:00Z")
        self.assertEqual(
            sorted(data["platforms"]),
            sorted(["windows-x86_64", "windows-x86_64-nsis", "windows-x86_64-msi", "darwin-aarch64",
                    "darwin-x86_64", "linux-x86_64", "linux-x86_64-appimage"]),
        )
        nsis = data["platforms"]["windows-x86_64"]
        self.assertEqual(nsis["signature"], "sig-Fairfold-Tally_0.1.0_x64-setup.exe")
        self.assertEqual(
            nsis["url"],
            "https://github.com/The-Pixel-Scientists/Tally/releases/download/v0.1.0/Fairfold-Tally_0.1.0_x64-setup.exe",
        )
        self.assertEqual(data["platforms"]["darwin-x86_64"]["signature"], "sig-Fairfold-Tally_macos-x64.app.tar.gz")

    def test_missing_signature(self):
        (self.folder / "Fairfold-Tally_0.1.0_amd64.AppImage.sig").unlink()
        with self.assertRaisesRegex(rm.ManifestError, "has no signature"):
            self.build()

    def test_missing_platform(self):
        (self.folder / "Fairfold-Tally_macos-arm64.app.tar.gz").unlink()
        with self.assertRaisesRegex(rm.ManifestError, "darwin-aarch64"):
            self.build()

    def test_two_candidates(self):
        (self.folder / "Other-setup.exe").write_bytes(b"x")
        with self.assertRaisesRegex(rm.ManifestError, "expected one file"):
            self.build()

    def test_full_installers_left_out(self):
        for name in ("Fairfold-Tally_0.1.0_x64-full-setup.exe", "Fairfold-Tally_0.1.0_x64_en-US-full.msi"):
            (self.folder / name).write_bytes(b"x")
            (self.folder / f"{name}.sig").write_text("sig")
        data = self.build()
        self.assertEqual(data["platforms"]["windows-x86_64"]["signature"], "sig-Fairfold-Tally_0.1.0_x64-setup.exe")
        self.assertEqual(data["platforms"]["windows-x86_64-msi"]["signature"], "sig-Fairfold-Tally_0.1.0_x64_en-US.msi")

    def test_tag_must_start_with_v(self):
        with self.assertRaisesRegex(rm.ManifestError, "starts with v"):
            self.build(tag="0.1.0")


def addon_archive(folder, platform, meta=None, sign=True, name="duckdb"):
    meta = meta or {"name": name, "version": "2.0.1", "tally": "0.1.0", "python": "3.12",
                    "platform": platform}
    path = folder / f"tally-addon-{name}_0.1.0_{platform}.tar.gz"
    with tarfile.open(path, "w:gz") as tar:
        for file, data in (("addon.json", json.dumps(meta).encode()), ("duckdb/__init__.py", b"")):
            info = tarfile.TarInfo(file)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    if sign:
        (folder / f"{path.name}.sig").write_text(f"sig-{platform}\n")
    return path


class AddonTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.archives = {p: addon_archive(self.folder, p) for p in rm.ADDON_PLATFORMS}
        self.room = addon_archive(self.folder, "any", name="plugin-room")

    def build(self):
        return rm.addons(self.folder, "v0.1.0", "The-Pixel-Scientists/Tally")

    def test_every_platform(self):
        data = self.build()
        self.assertEqual(data["duckdb"]["version"], "2.0.1")
        entry = data["duckdb"]["platforms"]["darwin-aarch64"]
        archive = self.archives["darwin-aarch64"]
        self.assertEqual(entry["signature"], "sig-darwin-aarch64")
        self.assertEqual(entry["sha256"], hashlib.sha256(archive.read_bytes()).hexdigest())
        self.assertEqual(
            entry["url"],
            "https://github.com/The-Pixel-Scientists/Tally/releases/download/v0.1.0/" + archive.name,
        )
        self.assertEqual(sorted(data["duckdb"]["platforms"]), sorted(rm.ADDON_PLATFORMS))

    def test_one_archive_for_every_platform(self):
        platforms = self.build()["plugin-room"]["platforms"]
        self.assertEqual(sorted(platforms), sorted(rm.ADDON_PLATFORMS))
        self.assertEqual({p["signature"] for p in platforms.values()}, {"sig-any"})
        self.assertEqual({p["url"].rsplit("/", 1)[1] for p in platforms.values()}, {self.room.name})
        self.room.unlink()
        with self.assertRaisesRegex(rm.ManifestError, "no plugin-room add-on"):
            self.build()

    def test_missing_platform(self):
        self.archives["linux-x86_64"].unlink()
        with self.assertRaisesRegex(rm.ManifestError, "linux-x86_64"):
            self.build()

    def test_missing_signature(self):
        (self.folder / (self.archives["windows-x86_64"].name + ".sig")).unlink()
        with self.assertRaisesRegex(rm.ManifestError, "has no signature"):
            self.build()

    def test_addon_json_must_match(self):
        addon_archive(self.folder, "darwin-x86_64",
                      {"name": "duckdb", "version": "2.0.1", "tally": "0.1.0", "platform": "linux-x86_64"})
        with self.assertRaisesRegex(rm.ManifestError, "does not match"):
            self.build()


if __name__ == "__main__":
    unittest.main()
