# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for scripts/native_libraries.py. Run: python3 -m unittest discover -s scripts/tests"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import native_libraries as nl  # noqa: E402


class NameTests(unittest.TestCase):
    def test_names_and_licences(self):
        cases = {
            "libgfortran-040039e1-0352e75f.so.5.0.0": ("gfortran", "GPL-3.0-or-later WITH GCC-exception-3.1"),
            "libquadmath.0.dylib": ("quadmath", "LGPL-2.1-or-later"),
            "libscipy_openblas64_-4b78795a.so": ("scipy_openblas64_", "BSD-3-Clause"),
            "libscipy_openblas-ad6b8c8d.dll": ("scipy_openblas", "BSD-3-Clause"),
            "libomp.dylib": ("omp", "Apache-2.0 WITH LLVM-exception"),
            "vcomp140.dll": ("vcomp140", "LicenseRef-Microsoft-Visual-C-Redistributable"),
            "msvcp140-0f2ea95580b32bcfc81c235d5751ce78.dll": ("msvcp140", "LicenseRef-Microsoft-Visual-C-Redistributable"),
            "libz.1.3.1.dylib": ("z", "Zlib"),
            "libmystery-12345678.so": ("mystery", "unknown"),
        }
        for file, (name, licence) in cases.items():
            with self.subTest(file=file):
                self.assertEqual(nl.library_name(file), name)
                self.assertEqual(nl.licence_for(name), licence)


class FolderTests(unittest.TestCase):
    def test_only_vendored_folders(self):
        site = Path(tempfile.mkdtemp())
        for rel in ("scipy.libs/libquadmath-2284e583.so.0.0.0", "sklearn/.dylibs/libomp.dylib",
                    "pyarrow/libarrow.so.2600", "numpy/_core/_multiarray_umath.cpython-312-x86_64-linux-gnu.so"):
            path = site / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"")
        rows = nl.vendored(site)
        self.assertEqual([(r["package"], r["library"]) for r in rows], [("scipy", "quadmath"), ("sklearn", "omp")])


if __name__ == "__main__":
    unittest.main()
