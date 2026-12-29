# SPDX-License-Identifier: Apache-2.0
"""A name given twice at the top of a module: the second quietly takes the first one's place."""
from __future__ import annotations

import ast
import collections
from pathlib import Path

import tally_engine


def test_no_module_gives_a_name_twice():
    twice = {}
    for path in Path(tally_engine.__file__).parent.rglob("*.py"):
        given = collections.Counter()
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                given[node.name] += 1
            elif isinstance(node, ast.Assign):
                given.update(t.id for t in node.targets if isinstance(t, ast.Name))
        if again := [n for n, k in given.items() if k > 1]:
            twice[path.name] = again
    assert not twice
