from __future__ import annotations

import io
import re
import types

import pytest
from rich.console import Console

from waypoint import clipboard, store
from waypoint.commands.bookmarks import (
    cmd_add,
    cmd_get,
    cmd_ls,
    cmd_mv,
    cmd_prune,
    cmd_rm,
    row_style,
    set_default_target,
)
from waypoint.constants import EXIT_ERROR, EXIT_OK
from waypoint.resolver import AddCmd, GetCmd, MvCmd, PruneCmd, RmCmd

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def test_add_explicit_alias_and_path(tmp_path, capsys):
    console = Console()
    target = tmp_path / "work"
    target.mkdir()

    cmd = AddCmd(alias="work", path=str(target))
    rc = cmd_add(cmd, console)
    assert rc == EXIT_OK

    b = store.load_bookmarks()
    assert b.bookmarks["work"] == str(target)


def test_rm_bookmark(tmp_path, capsys):
    console = Console()
    target = tmp_path / "work"
    target.mkdir()
    b = store.Bookmarks(bookmarks={"work": str(target)}, default="work")
    store.save_bookmarks(b)

    cmd = RmCmd(alias="work")
    rc = cmd_rm(cmd, console)
    assert rc == EXIT_OK

    b = store.load_bookmarks()
    assert "work" not in b.bookmarks
    assert b.default is None


def test_ls_bookmarks(tmp_path, capsys):
    console = Console()
    b = store.Bookmarks(bookmarks={"dev": str(tmp_path)}, default="dev")
    store.save_bookmarks(b)

    rc = cmd_ls(console)
    out = capsys.readouterr().out
    assert rc == EXIT_OK
    assert "dev *" in out


def test_rm_star_alias_vs_suffix(tmp_path):
    console = Console()
    target_dev = tmp_path / "dev"
    target_star = tmp_path / "devstar"
    target_dev.mkdir()
    target_star.mkdir()

    b = store.Bookmarks(
        bookmarks={"dev": str(target_dev), "dev*": str(target_star)}, default="dev"
    )
    store.save_bookmarks(b)

    # wp rm dev* removes dev*, leaving dev
    cmd = RmCmd(alias="dev*")
    rc = cmd_rm(cmd, console)
    assert rc == EXIT_OK
    b = store.load_bookmarks()
    assert "dev*" not in b.bookmarks
    assert "dev" in b.bookmarks
    assert b.default == "dev"

    # wp rm "dev *" removes default dev (using ls label syntax)
    cmd = RmCmd(alias="dev *")
    rc = cmd_rm(cmd, console)
    assert rc == EXIT_OK
    b = store.load_bookmarks()
    assert "dev" not in b.bookmarks
    assert b.default is None


def test_ls_empty_bookmarks(capsys):
    console = Console()
    store.save_bookmarks(store.Bookmarks(bookmarks={}, default=None))
    rc = cmd_ls(console)
    out = capsys.readouterr().out
    assert rc == EXIT_OK
    assert "No bookmarks yet" in out


def test_get_copies_and_prints(tmp_path, capsys, monkeypatch):
    console = Console()
    target = tmp_path / "prof"
    target.mkdir()
    b = store.Bookmarks(bookmarks={"prof": str(target)}, default=None)
    store.save_bookmarks(b)

    copied = []
    monkeypatch.setattr(clipboard, "pyperclip", types.SimpleNamespace(copy=copied.append))

    rc = cmd_get(GetCmd(alias="prof"), console)
    out = capsys.readouterr().out
    assert rc == EXIT_OK
    assert copied == [str(target)]
    assert str(target) in out


def test_get_default_when_no_alias(tmp_path, capsys, monkeypatch):
    console = Console()
    target = tmp_path / "dev"
    target.mkdir()
    b = store.Bookmarks(bookmarks={"dev": str(target)}, default="dev")
    store.save_bookmarks(b)

    copied = []
    monkeypatch.setattr(clipboard, "pyperclip", types.SimpleNamespace(copy=copied.append))

    rc = cmd_get(GetCmd(alias=None), console)
    capsys.readouterr()
    assert rc == EXIT_OK
    assert copied == [str(target)]


def test_row_style_combinations():
    assert row_style(has_default=False, is_cwd=False) is None
    assert row_style(has_default=True, is_cwd=False) == "bold green"
    assert row_style(has_default=False, is_cwd=True) == "bold white on bright_black"
    assert row_style(has_default=True, is_cwd=True) == "bold green on bright_black"


def test_ls_highlights_current_dir(monkeypatch, tmp_path, capsys):
    console = Console()
    b = store.Bookmarks(bookmarks={"here": str(tmp_path)}, default=None)
    store.save_bookmarks(b)
    monkeypatch.chdir(tmp_path)

    rc = cmd_ls(console)
    out = capsys.readouterr().out
    assert rc == EXIT_OK
    assert "here" in out


# --- delete + recreate scenarios -------------------------------------------


def test_rm_default_then_recreate_restores_default(tmp_path, capsys):
    """Removing the default alias and re-adding it auto-restores the default."""
    console = Console()
    target = tmp_path / "proj"
    target.mkdir()
    b = store.Bookmarks(bookmarks={"proj": str(target)}, default="proj")
    store.save_bookmarks(b)

    cmd = RmCmd(alias="proj")
    rc = cmd_rm(cmd, console)
    assert rc == EXIT_OK
    b = store.load_bookmarks()
    assert b.default is None

    cmd = AddCmd(alias="proj", path=str(target))
    rc = cmd_add(cmd, console)
    assert rc == EXIT_OK
    b = store.load_bookmarks()
    assert b.default == "proj"
    assert b.bookmarks["proj"] == str(target)


def test_rm_nondefault_then_recreate_does_not_set_default(tmp_path, capsys):
    """Removing a non-default alias and re-adding it does not touch the default."""
    console = Console()
    dev = tmp_path / "dev"
    web = tmp_path / "web"
    dev.mkdir()
    web.mkdir()
    b = store.Bookmarks(
        bookmarks={"dev": str(dev), "web": str(web)}, default="dev"
    )
    store.save_bookmarks(b)

    cmd = RmCmd(alias="web")
    rc = cmd_rm(cmd, console)
    assert rc == EXIT_OK

    cmd = AddCmd(alias="web", path=str(web))
    rc = cmd_add(cmd, console)
    assert rc == EXIT_OK
    b = store.load_bookmarks()
    assert b.default == "dev"
    assert "web" in b.bookmarks


def test_rm_default_then_explicit_default_clears_prev(tmp_path, capsys):
    """Explicitly setting a new default clears _prev_default."""
    console = Console()
    dev = tmp_path / "dev"
    web = tmp_path / "web"
    dev.mkdir()
    web.mkdir()
    b = store.Bookmarks(
        bookmarks={"dev": str(dev), "web": str(web)}, default="dev"
    )
    store.save_bookmarks(b)

    cmd = RmCmd(alias="dev")
    rc = cmd_rm(cmd, console)
    assert rc == EXIT_OK
    b = store.load_bookmarks()
    assert b._prev_default == "dev"

    # Explicitly setting a new default clears _prev_default
    set_default_target("web", console)
    assert rc == EXIT_OK
    b = store.load_bookmarks()
    assert b.default == "web"
    assert b._prev_default is None


def test_rm_then_recreate_different_alias_no_restore(tmp_path, capsys):
    """Re-adding under a different name does not restore the old default."""
    console = Console()
    target = tmp_path / "proj"
    target.mkdir()
    b = store.Bookmarks(bookmarks={"proj": str(target)}, default="proj")
    store.save_bookmarks(b)

    cmd = RmCmd(alias="proj")
    rc = cmd_rm(cmd, console)
    assert rc == EXIT_OK

    cmd = AddCmd(alias="proj2", path=str(target))
    rc = cmd_add(cmd, console)
    assert rc == EXIT_OK
    b = store.load_bookmarks()
    assert b.default is None
    assert "proj2" in b.bookmarks


# --- wp mv tests -----------------------------------------------------------


def test_mv_repoints_bookmark(tmp_path, capsys):
    console = Console()
    old = tmp_path / "old"
    new = tmp_path / "new"
    old.mkdir()
    new.mkdir()
    b = store.Bookmarks(bookmarks={"proj": str(old)}, default=None)
    store.save_bookmarks(b)

    cmd = MvCmd(alias="proj", new_path=str(new))
    rc = cmd_mv(cmd, console)
    assert rc == EXIT_OK
    b = store.load_bookmarks()
    assert b.bookmarks["proj"] == str(new)


def test_mv_preserves_default(tmp_path, capsys):
    console = Console()
    old = tmp_path / "old"
    new = tmp_path / "new"
    old.mkdir()
    new.mkdir()
    b = store.Bookmarks(bookmarks={"proj": str(old)}, default="proj")
    store.save_bookmarks(b)

    cmd = MvCmd(alias="proj", new_path=str(new))
    rc = cmd_mv(cmd, console)
    assert rc == EXIT_OK
    b = store.load_bookmarks()
    assert b.default == "proj"
    assert b.bookmarks["proj"] == str(new)


def test_mv_nonexistent_alias_errors(tmp_path, capsys):
    console = Console()
    target = tmp_path / "somewhere"
    target.mkdir()

    cmd = MvCmd(alias="nope", new_path=str(target))
    with pytest.raises(store.BookmarkNotFoundError):
        cmd_mv(cmd, console)


def test_mv_nonexistent_path_errors(tmp_path, capsys):
    console = Console()
    b = store.Bookmarks(bookmarks={"proj": str(tmp_path)}, default=None)
    store.save_bookmarks(b)

    cmd = MvCmd(alias="proj", new_path=str(tmp_path / "nope"))
    rc = cmd_mv(cmd, console)
    assert rc == EXIT_ERROR


def test_row_style_dead_is_dimmed():
    assert row_style(has_default=True, is_cwd=True, is_alive=False) == "dim"
    assert row_style(has_default=False, is_cwd=False, is_alive=False) == "dim"
    assert row_style(has_default=True, is_cwd=False, is_alive=True) == "bold green"


def test_ls_flags_missing_path(tmp_path, capsys):
    console = Console()
    gone = tmp_path / "gone"
    alive = tmp_path / "alive"
    alive.mkdir()
    b = store.Bookmarks(
        bookmarks={"dead": str(gone), "live": str(alive)}, default=None
    )
    store.save_bookmarks(b)

    rc = cmd_ls(console)
    out = capsys.readouterr().out
    assert rc == EXIT_OK
    assert "MISSING" in out
    assert "1 bookmark(s) point to missing paths" in out


def test_ls_missing_warning_renders_command_without_literal_tags(tmp_path):
    """The "wp mv" advice in the missing-paths warning is [bold]-tagged. warn()
    used to escape it, so the user saw a literal "[bold]wp mv ...[/bold]"."""
    gone = tmp_path / "gone"
    b = store.Bookmarks(bookmarks={"dead": str(gone)}, default=None)
    store.save_bookmarks(b)

    buf = io.StringIO()
    console = Console(
        file=buf,
        force_terminal=True,
        color_system="standard",
        legacy_windows=False,
        highlight=False,
        width=200,
    )
    assert cmd_ls(console) == EXIT_OK

    plain = _ANSI.sub("", buf.getvalue())
    assert "[bold]" not in plain
    assert "[/bold]" not in plain
    collapsed = " ".join(plain.split())
    assert "use wp mv <alias> <new_path> to repoint or wp prune to remove them" in collapsed


def test_ls_all_alive_no_warning(tmp_path, capsys):
    console = Console()
    b = store.Bookmarks(bookmarks={"dev": str(tmp_path)}, default=None)
    store.save_bookmarks(b)

    rc = cmd_ls(console)
    out = capsys.readouterr().out
    assert rc == EXIT_OK
    assert "MISSING" not in out
    assert "point to missing" not in out


def test_ls_missing_marker_is_not_dimmed(tmp_path):
    """The dead-row base style is "dim" and inline tags only override the
    properties they name, so a bare [red] marker inherits dim and renders
    fainter than the live path beside it. Lock the plain-red emission."""
    gone = tmp_path / "gone"
    b = store.Bookmarks(bookmarks={"dead": str(gone)}, default=None)
    store.save_bookmarks(b)

    buf = io.StringIO()
    console = Console(
        file=buf,
        force_terminal=True,
        color_system="standard",
        legacy_windows=False,
        highlight=False,
        width=120,
    )
    assert cmd_ls(console) == EXIT_OK

    out = buf.getvalue()
    assert "\x1b[31m[MISSING]" in out
    assert "\x1b[2;31m[MISSING]" not in out


def test_ls_escapes_bracketed_path_segment(tmp_path):
    """A path segment in [brackets] must survive rich's tag regex intact."""
    target = tmp_path / "[draft]"
    target.mkdir()
    b = store.Bookmarks(bookmarks={"proj": str(target)}, default=None)
    store.save_bookmarks(b)

    buf = io.StringIO()
    console = Console(file=buf, force_terminal=False, highlight=False, width=120)
    assert cmd_ls(console) == EXIT_OK

    assert str(target) in buf.getvalue()


def test_add_explicit_alias_uses_cwd(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    rc = cmd_add(AddCmd(alias="here", path=None), Console())
    capsys.readouterr()
    assert rc == EXIT_OK
    assert store.load_bookmarks().bookmarks["here"] == str(tmp_path)


def test_get_error_paths_and_clipboard_failure(tmp_path, monkeypatch, capsys):
    console = Console()
    # 1. No default bookmark
    store.save_bookmarks(store.Bookmarks(bookmarks={}, default=None))
    assert cmd_get(GetCmd(alias=None), console) == EXIT_ERROR
    assert "No default bookmark" in capsys.readouterr().out

    # 2. Default bookmark points to missing key
    store.save_bookmarks(store.Bookmarks(bookmarks={}, default="ghost"))
    assert cmd_get(GetCmd(alias=None), console) == EXIT_ERROR
    assert "no longer exists" in capsys.readouterr().out

    # 3. Clipboard copy failure warns cleanly
    target = tmp_path / "proj"
    target.mkdir()
    store.save_bookmarks(store.Bookmarks(bookmarks={"proj": str(target)}, default="proj"))

    def fail_copy(_text):
        raise RuntimeError("no clipboard")

    monkeypatch.setattr(clipboard, "pyperclip", types.SimpleNamespace(copy=fail_copy))
    assert cmd_get(GetCmd(alias="proj"), console) == EXIT_OK
    assert "Couldn't copy to clipboard" in capsys.readouterr().out


# --- wp prune tests --------------------------------------------------------


def test_prune_removes_all_missing_and_keeps_alive(tmp_path, capsys):
    console = Console()
    alive = tmp_path / "alive"
    alive.mkdir()
    b = store.Bookmarks(
        bookmarks={
            "live": str(alive),
            "gone1": str(tmp_path / "gone1"),
            "gone2": str(tmp_path / "gone2"),
        },
        default="live",
    )
    store.save_bookmarks(b)

    rc = cmd_prune(PruneCmd(force=True), console)
    out = capsys.readouterr().out
    assert rc == EXIT_OK
    assert "Pruned 2 bookmark(s): gone1, gone2" in out
    assert "Warning" not in out

    after = store.load_bookmarks()
    assert after.bookmarks == {"live": str(alive)}
    assert after.default == "live"


def test_prune_warns_when_default_was_missing(tmp_path, capsys):
    console = Console()
    b = store.Bookmarks(bookmarks={"gone": str(tmp_path / "gone")}, default="gone")
    store.save_bookmarks(b)

    rc = cmd_prune(PruneCmd(force=True), console)
    out = capsys.readouterr().out
    assert rc == EXIT_OK
    assert "Pruned 1 bookmark(s): gone" in out
    assert "Warning" in out
    assert "default bookmark removed" in out

    after = store.load_bookmarks()
    assert after.bookmarks == {}
    assert after.default is None
    assert after._prev_default == "gone"


def test_prune_when_none_missing_hints(tmp_path, capsys):
    console = Console()
    alive = tmp_path / "alive"
    alive.mkdir()
    store.save_bookmarks(store.Bookmarks(bookmarks={"live": str(alive)}, default="live"))

    rc = cmd_prune(PruneCmd(force=False), console)
    out = capsys.readouterr().out
    assert rc == EXIT_OK
    assert "No missing bookmarks to prune." in out
    assert store.load_bookmarks().bookmarks == {"live": str(alive)}


def test_prune_prompts_and_respects_yes_no_and_eof(tmp_path, monkeypatch, capsys):
    from waypoint.prompts import PromptCancelled

    console = Console()
    gone = tmp_path / "gone"
    store.save_bookmarks(store.Bookmarks(bookmarks={"gone": str(gone)}, default=None))

    # 1. Decline (N)
    monkeypatch.setattr("waypoint.prompts.Confirm.ask", lambda *a, **k: False)
    rc = cmd_prune(PruneCmd(force=False), console)
    out = capsys.readouterr().out
    assert rc == EXIT_OK
    assert "Cancelled." in out
    assert "gone" in out
    assert "gone" in store.load_bookmarks().bookmarks

    # 2. EOFError raises PromptCancelled
    def raise_eof(*_a, **_k):
        raise EOFError

    monkeypatch.setattr("waypoint.prompts.Confirm.ask", raise_eof)
    with pytest.raises(PromptCancelled):
        cmd_prune(PruneCmd(force=False), console)

    # 3. Confirm (y) removes bookmark
    monkeypatch.setattr("waypoint.prompts.Confirm.ask", lambda *a, **k: True)
    rc = cmd_prune(PruneCmd(force=False), console)
    out = capsys.readouterr().out
    assert rc == EXIT_OK
    assert "Pruned 1 bookmark(s): gone" in out
    assert store.load_bookmarks().bookmarks == {}


def test_prune_rechecks_existence_under_lock(tmp_path, monkeypatch, capsys):
    console = Console()
    gone = tmp_path / "revived"
    store.save_bookmarks(store.Bookmarks(bookmarks={"rev": str(gone)}, default=None))

    def revive_and_confirm(*_a, **_k):
        gone.mkdir()
        return True

    monkeypatch.setattr("waypoint.prompts.Confirm.ask", revive_and_confirm)
    rc = cmd_prune(PruneCmd(force=False), console)
    out = capsys.readouterr().out
    assert rc == EXIT_OK
    assert "No missing bookmarks to prune." in out
    assert "rev" in store.load_bookmarks().bookmarks
