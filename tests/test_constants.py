"""Constant integrity tests."""

from waypoint.constants import (
    EXIT_ERROR,
    EXIT_OK,
    EXIT_USAGE,
    HISTORY_PREVIEW,
    TEMP_SLOT,
    UNDO_STACK,
)
from waypoint.resolver import RESERVED


def test_temp_slot_not_reserved():
    """TEMP_SLOT must not be a reserved keyword (parser would eat it)."""
    assert TEMP_SLOT not in RESERVED


def test_exit_codes_are_distinct():
    assert len({EXIT_OK, EXIT_ERROR, EXIT_USAGE}) == 3


def test_exit_codes_are_ints():
    assert isinstance(EXIT_OK, int)
    assert isinstance(EXIT_ERROR, int)
    assert isinstance(EXIT_USAGE, int)


def test_undo_stack_is_positive_int():
    assert isinstance(UNDO_STACK, int)
    assert UNDO_STACK > 0


def test_history_preview_is_positive_int():
    assert isinstance(HISTORY_PREVIEW, int)
    assert HISTORY_PREVIEW > 0
    assert HISTORY_PREVIEW < UNDO_STACK


def test_source_and_scripts_are_pure_ascii():
    """All .py and .ps1 files must be ASCII-only to avoid cp1252/profile encoding issues."""
    from pathlib import Path

    repo_root = Path(__file__).resolve().parent.parent
    for folder in ("waypoint", "tests", "scripts"):
        for path in (repo_root / folder).rglob("*"):
            if path.suffix in (".py", ".ps1"):
                text = path.read_text(encoding="utf-8")
                bad = [
                    (i + 1, c)
                    for i, line in enumerate(text.splitlines())
                    for c in line
                    if ord(c) > 127
                ]
                assert not bad, f"Non-ASCII in {path.relative_to(repo_root)}: {bad}"
    install_ps1 = repo_root / "install.ps1"
    text = install_ps1.read_text(encoding="utf-8")
    bad = [(i + 1, c) for i, line in enumerate(text.splitlines()) for c in line if ord(c) > 127]
    assert not bad, f"Non-ASCII in install.ps1: {bad}"
