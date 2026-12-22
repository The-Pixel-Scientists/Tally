# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for scripts/build_plugin_room.py. Run: python3 -m unittest discover -s scripts/tests"""

import ast
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build_plugin_room as room  # noqa: E402

ENGINE = room.ROOT / "engine" / "tally_engine"


def constant(file: Path, name: str):
    """A constant from the engine, read without importing what the engine needs."""
    for node in ast.parse(file.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == name:
            return ast.literal_eval(node.value)
    raise AssertionError(f"{file.name} has no {name}")


class PluginRoomTests(unittest.TestCase):
    def test_holds_what_the_engine_asks_for(self):
        self.assertEqual(room.CORE, constant(ENGINE / "room" / "__init__.py", "CORE"))
        self.assertEqual(room.LIBRARIES, constant(ENGINE / "plugins.py", "LIBRARIES"))
        self.assertEqual(room.NAME, constant(ENGINE / "room" / "__init__.py", "NAME"))

    def test_every_licence_is_allowed(self):
        allowed = set(json.loads((room.ROOT / "licence-policy.json").read_text(encoding="utf-8"))["allowed"])
        for name, (_, licence) in room.LICENCES.items():
            self.assertLessEqual(set(licence.replace(" OR ", " AND ").split(" AND ")), allowed, name)

    def test_takes_what_a_library_depends_on(self):
        packages = {n: {"depends": []} for n in room.LIBRARIES} | {"scikit-learn": {"depends": ["threadpoolctl"]}, "Threadpoolctl": {"depends": ["numpy"]}, "other": {}}
        self.assertEqual(list(room.wheels({"packages": packages})), sorted([*room.LIBRARIES, "threadpoolctl"]))

    def test_a_new_version_stops_until_its_licence_is_read(self):
        found = {name: {"version": version} for name, (version, _) in room.LICENCES.items()}
        room.check_licences(found)
        found["numpy"] = {"version": "9.9"}
        with self.assertRaisesRegex(SystemExit, "numpy"):
            room.check_licences(found)

    def test_refuses_a_wheel_that_is_not_the_one_listed(self):
        folder = Path(tempfile.mkdtemp())
        good = {"file_name": "x-1.whl", "sha256": hashlib.sha256(b"right").hexdigest()}
        with mock.patch.object(room.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"right")):
            room.fetch("1", good, folder)
        self.assertEqual((folder / "x-1.whl").read_bytes(), b"right")
        with mock.patch.object(room.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"wrong")):
            with self.assertRaisesRegex(SystemExit, "is not the file"):
                room.fetch("1", good, Path(tempfile.mkdtemp()))
        with self.assertRaisesRegex(SystemExit, "other than a wheel"):
            room.fetch("1", {**good, "file_name": "../x-1.whl"}, folder)


if __name__ == "__main__":
    unittest.main()
