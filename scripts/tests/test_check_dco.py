# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for scripts/check_dco.py. Run: python3 -m unittest discover -s scripts/tests"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import check_dco  # noqa: E402


def commit(body, email="ada@example.org"):
    return {"sha": "0" * 40, "name": "Ada", "email": email, "body": body}


class ProblemTests(unittest.TestCase):
    def test_signed_off_by_author(self):
        self.assertIsNone(check_dco.problem(commit("Fix\n\nSigned-off-by: Ada <ada@example.org>")))

    def test_email_case_is_ignored(self):
        self.assertIsNone(check_dco.problem(commit("Fix\n\nSigned-off-by: Ada <Ada@Example.org>")))

    def test_missing(self):
        self.assertEqual(check_dco.problem(commit("Fix")), "has no Signed-off-by line")

    def test_signed_off_by_someone_else(self):
        reason = check_dco.problem(commit("Fix\n\nSigned-off-by: Bob <bob@example.org>"))
        self.assertIn("not by its author", reason)

    def test_mention_in_prose_does_not_count(self):
        self.assertIsNotNone(check_dco.problem(commit("Fix the Signed-off-by: Ada <ada@example.org> parser")))


class RepositoryTests(unittest.TestCase):
    def test_range_in_a_real_repository(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {**os.environ, "GIT_AUTHOR_NAME": "Ada", "GIT_AUTHOR_EMAIL": "ada@example.org",
                   "GIT_COMMITTER_NAME": "Ada", "GIT_COMMITTER_EMAIL": "ada@example.org"}

            def git(*args):
                return subprocess.run(["git", *args], cwd=folder, env=env, check=True,
                                      capture_output=True, text=True).stdout.strip()

            git("init", "-q", "-b", "main")
            git("commit", "-q", "--allow-empty", "-m", "Base")
            base = git("rev-parse", "HEAD")
            git("commit", "-q", "--allow-empty", "-s", "-m", "Signed")
            cwd = os.getcwd()
            os.chdir(folder)
            try:
                self.assertEqual(check_dco.main([base, "HEAD"]), 0)
                git("commit", "-q", "--allow-empty", "-m", "Unsigned")
                self.assertEqual(check_dco.main([base, "HEAD"]), 1)
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
