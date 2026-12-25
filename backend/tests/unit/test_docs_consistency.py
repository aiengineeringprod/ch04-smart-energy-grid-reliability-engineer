"""The Explain the Code excerpts in the UI must still appear verbatim in the source they cite.

The check needs the whole project tree, so it looks for frontend/src/data/codeSnippets.ts from the
backend directory upward and skips when the frontend is not present (for example inside the API image).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest


def _find_snippet_file() -> Path | None:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "frontend" / "src" / "data" / "codeSnippets.ts"
        if candidate.exists():
            return candidate
    return None


SNIPPET_FILE = _find_snippet_file()
BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _parse_snippets(text: str) -> list[tuple[str, list[str]]]:
    blocks = re.findall(r"file: '([^']+)',.*?lines: \[(.*?)\],", text, flags=re.DOTALL)
    parsed = []
    for file_name, body in blocks:
        lines = [m.encode().decode("unicode_escape") for m in re.findall(r"'((?:[^'\\]|\\.)*)'", body)]
        parsed.append((file_name, lines))
    return parsed


@pytest.mark.skipif(SNIPPET_FILE is None, reason="frontend source not present in this image")
def test_code_snippets_exist_verbatim_in_source() -> None:
    snippets = _parse_snippets(SNIPPET_FILE.read_text(encoding="utf-8"))
    assert len(snippets) >= 5, "expected at least five explain-the-code excerpts"
    for file_name, lines in snippets:
        assert file_name.startswith("backend/"), file_name
        source = (BACKEND_ROOT.parent / file_name).read_text(encoding="utf-8")
        for line in lines:
            assert line.strip() in source, f"snippet line not found in {file_name}: {line!r}"
