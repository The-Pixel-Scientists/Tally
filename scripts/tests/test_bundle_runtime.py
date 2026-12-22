# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for scripts/bundle_runtime.py's drop_sources (#49).
Run: python3 -m unittest discover -s scripts/tests"""

import compileall
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bundle_runtime  # noqa: E402


class DropSources(unittest.TestCase):
    def runtime(self):
        root = Path(tempfile.mkdtemp())
        site = root / "lib/python3/site-packages"
        for name, text in {
            "somelib/__init__.py": "from .core import answer\n",
            "somelib/core.py": "answer = 42\n",
            "tally_engine/__init__.py": "",
            "tally_engine/replay.py": "kept = True\n",
        }.items():
            (site / name).parent.mkdir(parents=True, exist_ok=True)
            (site / name).write_text(text)
        compileall.compile_dir(root, quiet=1, invalidation_mode=compileall.py_compile.PycInvalidationMode.UNCHECKED_HASH)
        (site / "broken.py").write_text("this is not python\n")
        return root, site

    def test_libraries_keep_only_compiled_files(self):
        root, site = self.runtime()
        saved = bundle_runtime.drop_sources(root)
        self.assertGreater(saved, 0)
        self.assertFalse((site / "somelib/core.py").exists())
        self.assertTrue((site / "somelib/core.pyc").exists())
        self.assertFalse((site / "somelib/__pycache__").exists())

    def test_the_engine_keeps_its_sources(self):
        root, site = self.runtime()
        bundle_runtime.drop_sources(root)
        self.assertTrue((site / "tally_engine/replay.py").exists())
        self.assertTrue(any((site / "tally_engine/__pycache__").glob("replay.*.pyc")))

    def test_a_file_that_did_not_compile_keeps_its_source(self):
        root, site = self.runtime()
        bundle_runtime.drop_sources(root)
        self.assertTrue((site / "broken.py").exists())

    def test_the_library_still_imports(self):
        root, site = self.runtime()
        bundle_runtime.drop_sources(root)
        out = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(site)!r}); import somelib; print(somelib.answer)"],
                             capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), "42")


if __name__ == "__main__":
    unittest.main()
