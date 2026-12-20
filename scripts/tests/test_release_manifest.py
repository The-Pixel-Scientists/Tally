# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for scripts/release_manifest.py. Run: python3 -m unittest discover -s scripts/tests"""

import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import release_manifest as rm  # noqa: E402

FILES = [
    "Tally_0.1.0_x64-setup.exe",
    "Tally_0.1.0_x64_en-US.msi",
    "Tally_macos-arm64.app.tar.gz",
    "Tally_macos-x64.app.tar.gz",
    "Tally_0.1.0_amd64.AppImage",
]
NOW = dt.datetime(2026, 12, 20, 12, 0, tzinfo=dt.timezone.utc)


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        for name in FILES:
            (self.folder / name).write_bytes(b"x")
            (self.folder / f"{name}.sig").write_text(f"sig-{name}\n")
        # Files that are not updater targets are ignored.
        (self.folder / "Tally_0.1.0_amd64.deb").write_bytes(b"x")
        (self.folder / "Tally_0.1.0_aarch64.dmg").write_bytes(b"x")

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
        self.assertEqual(nsis["signature"], "sig-Tally_0.1.0_x64-setup.exe")
        self.assertEqual(
            nsis["url"],
            "https://github.com/The-Pixel-Scientists/Tally/releases/download/v0.1.0/Tally_0.1.0_x64-setup.exe",
        )
        self.assertEqual(data["platforms"]["darwin-x86_64"]["signature"], "sig-Tally_macos-x64.app.tar.gz")

    def test_missing_signature(self):
        (self.folder / "Tally_0.1.0_amd64.AppImage.sig").unlink()
        with self.assertRaisesRegex(rm.ManifestError, "has no signature"):
            self.build()

    def test_missing_platform(self):
        (self.folder / "Tally_macos-arm64.app.tar.gz").unlink()
        with self.assertRaisesRegex(rm.ManifestError, "darwin-aarch64"):
            self.build()

    def test_two_candidates(self):
        (self.folder / "Other-setup.exe").write_bytes(b"x")
        with self.assertRaisesRegex(rm.ManifestError, "expected one file"):
            self.build()

    def test_tag_must_start_with_v(self):
        with self.assertRaisesRegex(rm.ManifestError, "starts with v"):
            self.build(tag="0.1.0")


if __name__ == "__main__":
    unittest.main()
