# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the store listings (#33): scripts/winget_manifests.py and the
AppStream metainfo. Run: python3 -m unittest discover -s scripts/tests"""

import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import winget_manifests  # noqa: E402

SUMS = """\
45bbf31b44040dffab375715d6b007e5c56525325f1c3c86f695bc7a17514790  Fairfold-Tally_1.0.0_x64-full-setup.exe
f789da4719ee54ff4411a193553c714a1b0ab57df30f0a3259f9c8644eaaa053  Fairfold-Tally_1.0.0_x64-setup.exe
19b4aaed396a6d6d27b8c5157124b0df600bf2f6aad814cdc3324588e0aa3bd5  Fairfold-Tally_1.0.0_x64-setup.exe.sig
"""


class WingetManifests(unittest.TestCase):
    def write(self, sums=SUMS):
        out = Path(tempfile.mkdtemp())
        sums_file = out / "SHA256SUMS"
        sums_file.write_text(sums, encoding="utf-8")
        winget_manifests.main(["--tag", "v1.0.0", "--sums", str(sums_file), "--out", str(out)])
        return out / "manifests/t/ThePixelScientists/Tally/1.0.0"

    def test_writes_the_three_files_winget_pkgs_wants(self):
        folder = self.write()
        self.assertEqual(
            sorted(p.name for p in folder.iterdir()),
            [
                "ThePixelScientists.Tally.installer.yaml",
                "ThePixelScientists.Tally.locale.en-GB.yaml",
                "ThePixelScientists.Tally.yaml",
            ],
        )

    def test_the_installer_is_the_per_user_nsis_one_and_not_the_full_one(self):
        text = (self.write() / "ThePixelScientists.Tally.installer.yaml").read_text()
        self.assertIn("InstallerType: nullsoft", text)
        self.assertIn("Scope: user", text)
        self.assertIn("/download/v1.0.0/Fairfold-Tally_1.0.0_x64-setup.exe'", text)
        self.assertIn("InstallerSha256: F789DA4719EE54FF4411A193553C714A1B0AB57DF30F0A3259F9C8644EAAA053", text)
        self.assertNotIn("full", text)

    def test_a_missing_hash_stops_it(self):
        with self.assertRaises(SystemExit):
            self.write(sums="f789da4719ee54ff4411a193553c714a1b0ab57df30f0a3259f9c8644eaaa053  other.exe\n")

    def test_text_that_yaml_would_misread_is_quoted(self):
        self.assertEqual(winget_manifests.quote("plain words"), "plain words")
        self.assertEqual(winget_manifests.quote("a: b"), "'a: b'")
        self.assertEqual(winget_manifests.quote("it's #1"), "'it''s #1'")

    def test_every_data_file_tally_opens_is_listed(self):
        conf = json.loads((ROOT / "src-tauri/tauri.linux.conf.json").read_text())
        opened = sorted(e for a in conf["bundle"]["fileAssociations"] for e in a["ext"])
        text = (self.write() / "ThePixelScientists.Tally.installer.yaml").read_text()
        listed = sorted(line[2:] for line in text.split("FileExtensions:\n")[1].split("Installers:")[0].splitlines())
        self.assertEqual(listed, opened)

    def test_refuses_a_tag_that_is_not_a_version(self):
        with self.assertRaises(SystemExit):
            winget_manifests.main(["--tag", "latest", "--sums", "/dev/null"])


class Metainfo(unittest.TestCase):
    path = ROOT / "src-tauri/linux/org.thepixelscientists.tally.metainfo.xml"

    def setUp(self):
        # The file is the one in this repository.
        # nosemgrep: python.lang.security.use-defused-xml-parse.use-defused-xml-parse
        self.root = ET.parse(self.path).getroot()

    def test_its_id_is_the_apps_identifier(self):
        conf = json.loads((ROOT / "src-tauri/tauri.conf.json").read_text())
        self.assertEqual(self.root.findtext("id"), conf["identifier"])

    def test_every_screenshot_is_in_the_repository(self):
        prefix = "https://raw.githubusercontent.com/The-Pixel-Scientists/Tally/main/"
        images = [i.text for i in self.root.iter("image")]
        self.assertTrue(images)
        for url in images:
            self.assertTrue(url.startswith(prefix), url)
            self.assertTrue((ROOT / url[len(prefix):]).is_file(), url)

    def test_the_deb_and_rpm_install_it(self):
        conf = json.loads((ROOT / "src-tauri/tauri.linux.conf.json").read_text())
        for kind in ("deb", "rpm"):
            files = conf["bundle"]["linux"][kind]["files"]
            self.assertEqual(
                files["/usr/share/metainfo/org.thepixelscientists.tally.metainfo.xml"],
                "linux/org.thepixelscientists.tally.metainfo.xml",
            )

    def test_releases_run_newest_first(self):
        versions = [tuple(map(int, r.get("version").split("."))) for r in self.root.iter("release")]
        self.assertEqual(versions, sorted(versions, reverse=True))


if __name__ == "__main__":
    unittest.main()
