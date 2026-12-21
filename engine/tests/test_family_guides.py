# SPDX-License-Identifier: AGPL-3.0-or-later
"""The guide's family pages (docs/guide/) list every analysis as the
catalogue describes it (#31)."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "family_guides.py"


def test_each_family_page_lists_its_analyses_as_the_catalogue_has_them():
    spec = importlib.util.spec_from_file_location("family_guides", SCRIPT)
    guides = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guides)
    for path, text in guides.pages().items():
        assert path.exists(), f"{path.name} is missing: run engine/scripts/family_guides.py"
        assert path.read_text(encoding="utf-8") == text, f"{path.name} is behind the catalogue: run engine/scripts/family_guides.py"
        assert "To write" not in text, f"{path.name} still has places marked for words to be written"
