"""Resolver tests: greedy alias parsing, add-form disambiguation, alias validation."""

import pytest

from waypoint.resolver import (
    FORCE_FLAG,
    RESERVED,
    AddCmd,
    ConfigCmd,
    DefaultCmd,
    GetCmd,
    HelpCmd,
    HistoryCmd,
    LsCmd,
    NavCmd,
    OpenCmd,
    PruneCmd,
    RecordHistoryCmd,
    RmCmd,
    SetCmd,
    StoreCmd,
    UndoCmd,
    UsageError,
    parse_args,
    resolve_user_path,
    validate_alias,
)


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        ([], NavCmd()),
        (["dev"], NavCmd(alias="dev")),
        (["_record_history", r"C:\path"], RecordHistoryCmd(origins=[r"C:\path"])),
        (
            ["_record_history", r"C:\path1", r"C:\path2"],
            RecordHistoryCmd(origins=[r"C:\path1", r"C:\path2"]),
        ),
        (["add"], AddCmd(alias=None, path=None)),
        (["add", "dev"], AddCmd(alias="dev", path=None)),
        (["add", "."], AddCmd(alias=None, path=".")),
        (["add", "dev", "."], AddCmd(alias="dev", path=".")),
        (["add", ".", "dev"], AddCmd(alias="dev", path=".")),  # shorthand for `add dev .`
        (["add", r"C:\path"], AddCmd(alias=None, path=r"C:\path")),
        (["add", "dev", r"C:\path"], AddCmd(alias="dev", path=r"C:\path")),
        (["rm", "dev"], RmCmd(alias="dev")),
        (["prune"], PruneCmd(force=False)),
        (["prune", "--force"], PruneCmd(force=True)),
        (["prune", "-F"], PruneCmd(force=True)),
        (["ls"], LsCmd()),
        (["list"], LsCmd()),
        (["default", "dev"], DefaultCmd(arg="dev")),
        (["default", "."], DefaultCmd(arg=".")),
        (["default", r"C:\path"], DefaultCmd(arg=r"C:\path")),
        (["set"], SetCmd(arg=None)),
        (["set", "."], SetCmd(arg=".")),
        (["set", "dev"], SetCmd(arg="dev")),
        (["set", r"C:\path"], SetCmd(arg=r"C:\path")),
        (["get"], GetCmd(alias=None)),
        (["get", "dev"], GetCmd(alias="dev")),
        (["config"], ConfigCmd(target=None)),
        (["config", "home", r"C:\home"], ConfigCmd(target=r"C:\home")),
        (["store"], StoreCmd(arg=None)),
        (["store", "dev"], StoreCmd(arg="dev")),
        (["store", r"C:\home"], StoreCmd(arg=r"C:\home")),
        (["help"], HelpCmd()),
        (["--help"], HelpCmd()),
        (["-h"], HelpCmd()),
        (["-?"], HelpCmd()),
        (["--help-full"], HelpCmd(full=True)),
        (["help", "--full"], HelpCmd(full=True)),
        (["help", "--all"], HelpCmd(full=True)),
        (["help", "full"], HelpCmd(full=True)),
        (["help", "all"], HelpCmd(full=True)),
        (["help", "f"], HelpCmd(full=True)),
        (["help", "a"], HelpCmd(full=True)),
        (["help", "--help-full"], HelpCmd(full=True)),
        (["--help", "--full"], HelpCmd(full=True)),
        (["history"], HistoryCmd(full=False)),
        (["h"], HistoryCmd(full=False)),
        (["history", "3"], HistoryCmd(count=3)),
        (["h", "2"], HistoryCmd(count=2)),
        (["history", "0"], HistoryCmd(count=0)),
        (["h", "0"], HistoryCmd(count=0)),
        (["history", "--all"], HistoryCmd(full=True)),
        (["history", "--full"], HistoryCmd(full=True)),
        (["history", "all"], HistoryCmd(full=True)),
        (["history", "full"], HistoryCmd(full=True)),
        (["history", "a"], HistoryCmd(full=True)),
        (["history", "f"], HistoryCmd(full=True)),
        (["h", "--all"], HistoryCmd(full=True)),
        (["h", "a"], HistoryCmd(full=True)),
        (["undo"], UndoCmd(steps=1)),
        (["u"], UndoCmd(steps=1)),
        (["undo", "3"], UndoCmd(steps=3)),
        (["u", "2"], UndoCmd(steps=2)),
        (["undo", "0"], UndoCmd(steps=0)),
        (["u", "0"], UndoCmd(steps=0)),
        (["U"], UndoCmd(steps=0)),
        (["uu"], UndoCmd(steps=0)),
        (["U", "2"], UndoCmd(steps=2)),
        (["uu", "3"], UndoCmd(steps=3)),
        (["."], OpenCmd(kind="explorer")),
        (["-vs"], OpenCmd(kind="code")),
    ],
)
def test_parse_args(argv, expected):
    cmd = parse_args(argv)
    assert cmd == expected


def test_add_existing_dir_is_path_form(tmp_path):
    cmd = parse_args(["add", str(tmp_path)])
    assert cmd == AddCmd(alias=None, path=str(tmp_path))


@pytest.mark.parametrize(
    "argv",
    [
        ["rm"],
        ["rm", "a", "b"],
        ["prune", "x"],
        ["prune", "--force", "extra"],
        ["default"],
        ["default", "a", "b"],
        ["set", "a", "b"],
        ["get", "a", "b"],
        ["ls", "x"],
        ["list", "x"],
        ["help", "x"],
        ["--help-full", "x"],
        ["history", "x"],
        ["history", "--full", "extra"],
        ["h", "x"],
        ["h", "a", "b"],
        ["undo", "x"],
        ["undo", "-1"],
        ["undo", "1", "2"],
        ["u", "1", "2"],
        [".", "x"],
        ["-vs", "x"],
        ["add", "a", "b", "c"],
        ["config", "foo"],
        ["config", "home"],
        ["config", "home", "a", "b"],
    ],
)
def test_usage_errors(argv):
    with pytest.raises(UsageError):
        parse_args(argv)


@pytest.mark.parametrize(
    "name",
    [
        "",
        "my alias",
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
    ],
)
def test_validate_alias_rejects(name):
    with pytest.raises(UsageError):
        validate_alias(name)


def test_validate_alias_accepts_plain_name():
    validate_alias("dev")  # no exception


@pytest.mark.parametrize(
    ("path_str", "expected"),
    [
        (".", True),
        ("..", True),
        ("~", True),
        (r"C:\dev", True),
        ("C:/dev", True),
        ("dev/sub", True),
        (r"dev\sub", True),
        ("D:", True),
        ("~user", True),
        ("%APPDATA%", True),
        ("$env:USERPROFILE", True),
        ("dev", False),
        ("mybookmark", False),
    ],
)
def test_looks_like_path(path_str, expected):
    from waypoint.resolver import looks_like_path

    assert looks_like_path(path_str) is expected


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        ([], NavCmd(alias=None, force=False)),
        (["dev"], NavCmd(alias="dev", force=False)),
        (["-F"], NavCmd(alias=None, force=True)),
        (["-F", "dev"], NavCmd(alias="dev", force=True)),
        (["dev", "-F"], NavCmd(alias="dev", force=True)),
    ],
)
def test_parse_force_flag(argv, expected):
    assert parse_args(argv) == expected


@pytest.mark.parametrize("argv", [["-F", "a", "b"], ["dev", "extra"], ["dev", "-F", "extra"]])
def test_parse_force_flag_rejects_extra_args(argv):
    with pytest.raises(UsageError):
        parse_args(argv)


def test_resolve_user_path_expands_env_vars_and_drive_roots(monkeypatch, tmp_path):
    import os

    monkeypatch.setenv("WP_TEST_DIR", str(tmp_path))
    assert resolve_user_path("%WP_TEST_DIR%") == str(tmp_path)
    assert resolve_user_path("$env:WP_TEST_DIR") == str(tmp_path)
    assert resolve_user_path("$WP_TEST_DIR") == str(tmp_path)
    assert resolve_user_path("C:") == os.path.abspath("C:" + os.sep)


@pytest.mark.parametrize("argv", [["ls", "-F"], ["undo", "-F"], ["add", "-F"]])
def test_force_flag_does_not_hijack_reserved_commands(argv):
    """-F is a nav flag only. A reserved head must still reach its own subcommand,
    which either rejects the stray flag or ignores it -- never resolve to nav."""
    try:
        cmd = parse_args(argv)
    except UsageError:
        return  # rejecting the stray flag is the desired outcome
    assert not isinstance(cmd, NavCmd)


def test_force_flag_is_not_a_valid_alias_name():
    with pytest.raises(UsageError):
        validate_alias(FORCE_FLAG)


def test_reserved_set_matches_parser():
    # Every reserved keyword must dispatch to a subcommand or a usage error,
    # never to nav (greedy alias rule must not swallow reserved words).
    for keyword in RESERVED:
        if keyword == FORCE_FLAG:
            continue  # -F is a nav flag, not a subcommand: `wp -F` navigates.
        try:
            cmd = parse_args([keyword])
        except UsageError:
            continue  # arg-requiring keywords (rm, default) with no args
        assert not isinstance(cmd, NavCmd)
