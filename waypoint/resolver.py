"""Greedy alias parsing: reserved keywords first, anything else is a bookmark alias."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from waypoint.constants import EXIT_USAGE, WaypointError

__all__ = [
    "RESERVED",
    "FORCE_FLAG",
    "Command",
    "NavCmd",
    "AddCmd",
    "RmCmd",
    "MvCmd",
    "PruneCmd",
    "LsCmd",
    "DefaultCmd",
    "SetCmd",
    "GetCmd",
    "ConfigCmd",
    "StoreCmd",
    "HelpCmd",
    "HistoryCmd",
    "UndoCmd",
    "OpenCmd",
    "RecordHistoryCmd",
    "UsageError",
    "parse_args",
    "validate_alias",
    "looks_like_path",
    "resolve_user_path",
]

# -F is a nav flag rather than a subcommand: `wp <alias> -F` offers to create a
# missing target directory. Listed in RESERVED so validate_alias rejects it as a
# bookmark name, but handled before the reserved dispatch in parse_args --
# test_reserved_set_matches_parser exempts it, since a flag may legitimately
# resolve to nav.
FORCE_FLAG = "-F"

# `config` joins README's reserved list so that `wp config home <path>` (README,
# Data section) parses instead of being treated as a bookmark named "config".
RESERVED = {
    "_record_history",
    "add",
    "rm",
    "mv",
    "prune",
    "ls",
    "list",
    "default",
    "set",
    "get",
    "store",
    "config",
    "help",
    "--help",
    "--help-full",
    "undo",
    "u",
    "U",
    "uu",
    "history",
    "h",
    ".",
    "-vs",
    "-h",
    "-?",
    FORCE_FLAG,
}


class UsageError(WaypointError):
    """Raised on malformed invocations; the cli turns it into an exit code 2."""
    exit_code: int = EXIT_USAGE


@dataclass
class NavCmd:
    alias: str | None = None
    force: bool = False  # -F: offer to create the target directory if missing


@dataclass
class AddCmd:
    alias: str | None = None
    path: str | None = None


@dataclass
class RmCmd:
    alias: str


@dataclass
class MvCmd:
    alias: str
    new_path: str


@dataclass
class PruneCmd:
    force: bool = False


@dataclass
class LsCmd:
    pass


@dataclass
class DefaultCmd:
    arg: str


@dataclass
class SetCmd:
    arg: str | None = None


@dataclass
class GetCmd:
    alias: str | None = None


@dataclass
class ConfigCmd:
    target: str | None = None


@dataclass
class StoreCmd:
    arg: str | None = None


@dataclass
class HelpCmd:
    full: bool = False


@dataclass
class HistoryCmd:
    full: bool = False
    count: int | None = None


@dataclass
class UndoCmd:
    steps: int = 1


@dataclass
class OpenCmd:
    kind: str  # "explorer" or "code"


@dataclass
class RecordHistoryCmd:
    origins: list[str]


Command = (
    NavCmd
    | AddCmd
    | RmCmd
    | MvCmd
    | PruneCmd
    | LsCmd
    | DefaultCmd
    | SetCmd
    | GetCmd
    | ConfigCmd
    | StoreCmd
    | HelpCmd
    | HistoryCmd
    | UndoCmd
    | OpenCmd
    | RecordHistoryCmd
)


def parse_args(argv: list[str]) -> Command:
    """Parse the arguments after `wp`. First token: reserved keyword or bookmark alias."""
    if not argv:
        return NavCmd()
    head, rest = argv[0], argv[1:]
    if head == FORCE_FLAG:
        # Bare `wp -F` means the default bookmark; `wp -F <alias>` names one.
        rest = [a for a in rest if a != FORCE_FLAG]
        if len(rest) > 1:
            raise UsageError("usage: wp [-F] [<alias>]")
        return NavCmd(alias=rest[0] if rest else None, force=True)
    if head not in RESERVED:
        # Greedy alias rule. -F is stripped here so `wp <alias> -F` parses; a
        # reserved head falls through to the subcommand dispatch below, so
        # `wp ls -F` still reaches `ls` and rejects the stray flag.
        has_force = FORCE_FLAG in rest
        extra = [a for a in rest if a != FORCE_FLAG]
        if extra:
            raise UsageError("usage: wp [-F] [<alias>]")
        return NavCmd(alias=head, force=has_force)
    if head == "_record_history":
        if not rest:
            raise UsageError("usage: wp _record_history <path> ...")
        return RecordHistoryCmd(origins=rest)
    if head == "--help-full":
        _require(rest, 0, "wp --help-full takes no arguments")
        return HelpCmd(full=True)
    if head in ("help", "--help", "-h", "-?"):
        if not rest:
            return HelpCmd(full=False)
        if len(rest) == 1 and (rest[0] in FULL_FLAGS or rest[0] == "--help-full"):
            return HelpCmd(full=True)
        raise UsageError(f"wp {head} takes no arguments")
    if head in ("history", "h"):
        return _parse_history(rest)
    if head in ("undo", "u"):
        return _parse_undo(rest, default_steps=1)
    if head in ("U", "uu"):
        return _parse_undo(rest, default_steps=0)
    if head in (".", "-vs"):
        _require(rest, 0, f"wp {head} takes no arguments")
        return OpenCmd(kind="explorer" if head == "." else "code")
    if head in ("ls", "list"):
        _require(rest, 0, f"wp {head} takes no arguments")
        return LsCmd()
    if head == "add":
        return _parse_add(rest)
    if head == "rm":
        _require(rest, 1, "usage: wp rm <alias>")
        return RmCmd(alias=rest[0])
    if head == "mv":
        if len(rest) != 2:
            raise UsageError("usage: wp mv <alias> <new_path>")
        return MvCmd(alias=rest[0], new_path=rest[1])
    if head == "prune":
        if not rest:
            return PruneCmd(force=False)
        if len(rest) == 1 and rest[0] in ("--force", FORCE_FLAG):
            return PruneCmd(force=True)
        raise UsageError(f"usage: wp prune [--force|{FORCE_FLAG}]")
    if head == "default":
        _require(rest, 1, "usage: wp default <alias|path>")
        return DefaultCmd(arg=rest[0])
    if head == "set":
        if len(rest) > 1:
            raise UsageError("usage: wp set [alias|path]")
        return SetCmd(arg=rest[0] if rest else None)
    if head == "get":
        if len(rest) > 1:
            raise UsageError("usage: wp get [alias]")
        return GetCmd(alias=rest[0] if rest else None)
    if head == "store":
        if not rest:
            return StoreCmd(arg=None)
        if len(rest) == 1:
            return StoreCmd(arg=rest[0])
        raise UsageError("usage: wp store [alias|path]")
    # config
    if not rest:
        return ConfigCmd(target=None)
    if rest == ["home"]:
        raise UsageError("usage: wp config home <path>")
    if len(rest) == 2 and rest[0] == "home":
        return ConfigCmd(target=rest[1])
    raise UsageError("usage: wp config [home <path>]")


FULL_FLAGS = ("--full", "--all", "full", "all", "f", "a")


def _parse_history(rest: list[str]) -> Command:
    """`wp history` default window; `--full` full stack; `N` rows (0 = current dir)."""
    if not rest:
        return HistoryCmd(full=False)
    if len(rest) == 1:
        if rest[0] in FULL_FLAGS:
            return HistoryCmd(full=True)
        if rest[0].isdigit() and int(rest[0]) >= 0:
            return HistoryCmd(count=int(rest[0]))
    raise UsageError("usage: wp history [--full|--all|full|all|f|a|[N]]")


def _parse_undo(rest: list[str], default_steps: int = 1) -> Command:
    """`wp undo` or `wp undo <N>`; N is a 0-based history row (0 = current dir, 1 = last jump)."""
    if len(rest) > 1:
        raise UsageError("usage: wp undo [N]")
    if not rest:
        return UndoCmd(steps=default_steps)
    n = rest[0]
    if not n.isdigit() or int(n) < 0:
        raise UsageError("usage: wp undo [N]  (N must be a non-negative integer)")
    return UndoCmd(steps=int(n))


def _parse_add(rest: list[str]) -> Command:
    if len(rest) > 2:
        raise UsageError("usage: wp add [alias] [path]")
    if len(rest) == 0:
        return AddCmd(alias=None, path=None)
    if len(rest) == 1:
        arg = rest[0]
        if arg == "." or looks_like_path(arg):
            # Path-form: bookmark this path, prompt for a name.
            return AddCmd(alias=None, path=arg)
        return AddCmd(alias=arg, path=None)
    # Two args: <alias> <path>. `wp add . dev` is shorthand for `wp add dev .`.
    alias, path = rest
    if alias == ".":
        alias, path = path, "."
    return AddCmd(alias=alias, path=path)


def looks_like_path(arg: str) -> bool:
    """Return True if arg looks like a filesystem path rather than a bookmark alias."""
    if arg in ("~", ".", "..") or arg.startswith("~"):
        return True
    if any(sep in arg for sep in ("\\", "/")):
        return True
    if arg.startswith("%") and arg.endswith("%") and len(arg) > 2:
        return True
    if arg.startswith("$"):
        return True
    return len(arg) == 2 and arg[1] == ":" and arg[0].isalpha()


_PS_ENV_RE = re.compile(r"\$env:([A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE)


def resolve_user_path(raw: str) -> str:
    """Expand PowerShell/Windows/POSIX env vars, tilde, and bare drive roots to an absolute path."""
    normalized = _PS_ENV_RE.sub(r"$\1", raw)
    expanded = os.path.expanduser(os.path.expandvars(normalized))
    if len(expanded) == 2 and expanded[1] == ":" and expanded[0].isalpha():
        expanded += os.sep
    return os.path.abspath(expanded)


def _require(rest: list[str], count: int, message: str) -> None:
    if len(rest) != count:
        raise UsageError(message)


def validate_alias(name: str) -> None:
    """Reject names that would break lookup: empty, whitespace, reserved words."""
    if not name:
        raise UsageError("bookmark name can't be empty")
    if any(ch.isspace() for ch in name):
        raise UsageError(f"bookmark name can't contain spaces: {name!r}")
    if name in RESERVED:
        raise UsageError(f"{name!r} is a reserved word and can't be a bookmark name")
