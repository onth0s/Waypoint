"""Bookmark management command handlers."""

from __future__ import annotations

import os

from rich.console import Console
from rich.markup import escape
from rich.table import Column, Table

from waypoint import clipboard, store
from waypoint.constants import EXIT_ERROR, EXIT_OK, TEMP_SLOT
from waypoint.output import err, hint, ok, warn
from waypoint.prompts import confirm_prune, prompt_name
from waypoint.resolver import (
    AddCmd,
    DefaultCmd,
    GetCmd,
    MvCmd,
    PruneCmd,
    RmCmd,
    SetCmd,
    looks_like_path,
    resolve_user_path,
)

__all__ = [
    "cmd_add",
    "cmd_rm",
    "cmd_mv",
    "cmd_prune",
    "cmd_ls",
    "cmd_default",
    "cmd_set",
    "cmd_get",
    "set_default_target",
    "set_temp_slot",
    "row_style",
]


def cmd_add(cmd: AddCmd, console: Console) -> int:
    explicit_alias, path_arg = cmd.alias, cmd.path
    b = store.load_bookmarks()
    if path_arg is not None:
        target = resolve_user_path(path_arg)
    elif explicit_alias is not None:
        target = os.getcwd()
    else:
        target = clipboard.clipboard_path() or os.getcwd()
    target = resolve_user_path(target)
    if not os.path.isdir(target):
        err(console, f"not a directory: {target}")
        return EXIT_ERROR
    name = prompt_name(b, explicit_alias, console)
    with store.transaction():
        # Reload under lock in case another process added bookmarks
        b = store.load_bookmarks()
        b.bookmarks[name] = target
        b.restore_default_if_readded(name)
        store.save_bookmarks(b)
    ok(console, f"Saved {name} -> {target}")
    return EXIT_OK


def cmd_rm(cmd: RmCmd, console: Console) -> int:
    with store.transaction():
        b = store.load_bookmarks()
        alias = b.resolve_alias(cmd.alias)
        if alias not in b.bookmarks:
            raise store.BookmarkNotFoundError(alias)
        was_default = b.remove(alias)
        store.save_bookmarks(b)
    ok(console, f"Removed {alias}")
    if was_default:
        warn(console, "default bookmark removed -- run: [bold]wp default <alias>[/bold]")
    return EXIT_OK


def cmd_mv(cmd: MvCmd, console: Console) -> int:
    new_path = resolve_user_path(cmd.new_path)
    if not os.path.isdir(new_path):
        err(console, f"not a directory: {new_path}")
        return EXIT_ERROR
    with store.transaction():
        b = store.load_bookmarks()
        alias = b.resolve_alias(cmd.alias)
        if alias not in b.bookmarks:
            raise store.BookmarkNotFoundError(alias)
        b.bookmarks[alias] = new_path
        store.save_bookmarks(b)
    ok(console, f"Moved {alias} -> {new_path}")
    return EXIT_OK


def cmd_prune(cmd: PruneCmd, console: Console) -> int:
    """Remove all bookmarks whose target directory no longer exists."""
    b = store.load_bookmarks()
    missing = [(alias, path) for alias, path in b.bookmarks.items() if not os.path.isdir(path)]
    if not missing:
        hint(console, "No missing bookmarks to prune.")
        return EXIT_OK
    if not cmd.force:
        for alias, path in missing:
            console.print(f"  [cyan]{escape(alias)}[/cyan] -> {escape(path)}", soft_wrap=True)
        if not confirm_prune(len(missing), console):
            console.print("[yellow]Cancelled.[/yellow]")
            return EXIT_OK
    confirmed_aliases = {alias for alias, _ in missing}
    removed: list[str] = []
    with store.transaction():
        b = store.load_bookmarks()
        was_default = False
        for alias in list(b.bookmarks):
            if alias in confirmed_aliases and not os.path.isdir(b.bookmarks[alias]):
                if b.remove(alias):
                    was_default = True
                removed.append(alias)
        if removed:
            store.save_bookmarks(b)
    if not removed:
        hint(console, "No missing bookmarks to prune.")
        return EXIT_OK
    ok(console, f"Pruned {len(removed)} bookmark(s): {', '.join(removed)}")
    if was_default:
        warn(console, "default bookmark removed -- run: [bold]wp default <alias>[/bold]")
    return EXIT_OK


def row_style(has_default: bool, is_cwd: bool, is_alive: bool = True) -> str | None:
    """Row style for a bookmark: default marker, current-dir highlight, or both."""
    if not is_alive:
        return "dim"
    if has_default and is_cwd:
        return "bold green on bright_black"
    if is_cwd:
        return "bold white on bright_black"
    if has_default:
        return "bold green"
    return None


def cmd_ls(console: Console) -> int:
    b = store.load_bookmarks()
    if not b.bookmarks:
        hint(console, "No bookmarks yet. Add one with: [bold]wp add[/bold]")
        return EXIT_OK

    cwd = os.path.normcase(os.path.abspath(os.getcwd()))

    # Single-pass grouping: collect aliases and path info together
    # path_groups: norm_path -> {"path": display_path, "aliases": [alias, ...], "alive": is_alive}
    path_groups: dict[str, dict[str, object]] = {}
    missing_count = 0

    for alias, path in b.bookmarks.items():
        norm = os.path.normcase(path)
        if norm not in path_groups:
            is_alive = os.path.isdir(path)
            if not is_alive:
                missing_count += 1
            path_groups[norm] = {
                "path": path,
                "aliases": [alias],
                "alive": is_alive,
            }
        else:
            aliases_list = path_groups[norm]["aliases"]
            assert isinstance(aliases_list, list)
            aliases_list.append(alias)

    table = Table(
        Column("Alias", style="cyan"),
        Column("Path", style="bright_white", overflow="fold"),
        header_style="bold cyan",
        show_edge=True,
    )

    for _norm, info in path_groups.items():
        path = str(info["path"])
        aliases = info["aliases"]
        assert isinstance(aliases, list)
        is_alive = bool(info["alive"])
        has_default = any(a == b.default for a in aliases)
        is_cwd = os.path.normcase(os.path.abspath(path)) == cwd

        formatted_aliases = [
            f"{a} *" if a == b.default else a for a in aliases
        ]
        # escape(): bracketed segments otherwise match rich tag regex
        alias_str = escape(", ".join(formatted_aliases))
        safe_path = escape(path)
        marker = " [red not dim][MISSING][/red not dim]" if not is_alive else ""
        current_row_style = row_style(has_default, is_cwd, is_alive)
        table.add_row(alias_str, safe_path + marker, style=current_row_style)

    console.print(table)
    if missing_count:
        warn(
            console,
            f"{missing_count} bookmark(s) point to missing paths -- "
            "use [bold]wp mv <alias> <new_path>[/bold] to repoint "
            "or [bold]wp prune[/bold] to remove them",
        )
    else:
        hint(console, "* = default bookmark")
    return EXIT_OK


def set_temp_slot(target: str, b: store.Bookmarks, console: Console) -> int:
    """Point the default at a directory via the temp slot. Returns exit code."""
    if not os.path.isdir(target):
        err(console, f"not a directory: {target}")
        return EXIT_ERROR
    b.bookmarks[TEMP_SLOT] = target
    b.set_default(TEMP_SLOT)
    store.save_bookmarks(b)
    ok(console, f"Default is now {TEMP_SLOT} -> {target}")
    return EXIT_OK


def set_default_target(arg: str | None, console: Console) -> int:
    with store.transaction():
        b = store.load_bookmarks()
        if arg == ".":
            return set_temp_slot(os.getcwd(), b, console)
        if arg is None:
            return set_temp_slot(clipboard.clipboard_path() or os.getcwd(), b, console)
        resolved = b.resolve_alias(arg)
        if resolved in b.bookmarks:
            b.set_default(resolved)
            store.save_bookmarks(b)
            ok(console, f"Default is now {resolved}")
            return EXIT_OK
        if looks_like_path(arg):
            return set_temp_slot(resolve_user_path(arg), b, console)
    raise store.BookmarkNotFoundError(arg)


def cmd_default(cmd: DefaultCmd, console: Console) -> int:
    return set_default_target(cmd.arg, console)


def cmd_set(cmd: SetCmd, console: Console) -> int:
    return set_default_target(cmd.arg, console)


def cmd_get(cmd: GetCmd, console: Console) -> int:
    """Print a bookmark's path and copy it to the clipboard (default if no alias)."""
    b = store.load_bookmarks()
    if cmd.alias is not None:
        alias = b.resolve_alias(cmd.alias)
        target = b.bookmarks.get(alias)
        if target is None:
            raise store.BookmarkNotFoundError(alias)
    else:
        if b.default is None:
            err(console, "No default bookmark.")
            hint(console, "Set one with: [bold]wp default <alias>[/bold]")
            return EXIT_ERROR
        alias = b.default
        target = b.bookmarks.get(alias)
        if target is None:
            err(console, f"Default bookmark {alias!r} no longer exists.")
            return EXIT_ERROR
    console.print(f"[bold cyan]{escape(target)}[/bold cyan]", soft_wrap=True)
    if clipboard.copy_text(target):
        hint(console, "Copied to clipboard.")
    else:
        warn(console, "Couldn't copy to clipboard.")
    return EXIT_OK
