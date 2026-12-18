import os
import subprocess
import sys
from types import SimpleNamespace

import meldx.cli as cli
import pytest
from meldx.cli import parse_filters


def test_parse_filters_converts_booleans_and_preserves_strings() -> None:
    raw = "[('Enabled', true, 'true'), ('Disabled', false, 'false')]"

    assert parse_filters(raw) == [
        ("Enabled", True, "true"),
        ("Disabled", False, "false"),
    ]


def test_parse_empty_gvariant_filter_array() -> None:
    assert parse_filters("@a(sbs) []") == []


def test_main_merges_default_exclusions_and_removes_duplicates(
    monkeypatch, tmp_path
) -> None:
    (tmp_path / ".meldxrc").write_text('MELDX_DEFAULT_XCLUDE=(".git" "dist")\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.os, "environ", os.environ.copy())
    monkeypatch.setattr(
        sys,
        "argv",
        ["meldx", "-x", ".git", "-x", "build", "--", "../project-a"],
    )
    monkeypatch.setattr(cli, "get_filters", lambda: "@a(sbs) []")
    saved_filters = []
    meld_calls = []
    monkeypatch.setattr(cli, "set_filters", saved_filters.append)
    real_run = subprocess.run

    def run(command, **kwargs):
        if command[0] == "bash":
            return real_run(command, **kwargs)
        meld_calls.append(command)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(
        cli.subprocess,
        "run",
        run,
    )

    assert cli.main() == 0

    assert saved_filters == [
        "[('CLI Exclude', true, '{.git,dist,build}')]",
        "@a(sbs) []",
    ]
    assert meld_calls == [["meld", "../project-a"]]


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        (["project"], ["project"]),
        (["--", "--version"], ["--version"]),
        (["--version", "--", "project"], ["--version", "project"]),
        (["--", "--", "-project"], ["--", "-project"]),
    ],
)
def test_main_forwards_meld_arguments(
    monkeypatch, tmp_path, arguments, expected
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MELDX_DEFAULT_XCLUDE", raising=False)
    monkeypatch.setattr(sys, "argv", ["meldx", *arguments])
    meld_calls = []
    monkeypatch.setattr(
        cli.subprocess,
        "run",
        lambda command, **kwargs: meld_calls.append(command)
        or SimpleNamespace(returncode=0),
    )

    assert cli.main() == 0
    assert meld_calls == [["meld", *expected]]


def test_main_sources_current_directory_meldxrc(monkeypatch, tmp_path) -> None:
    (tmp_path / ".meldxrc").write_text(
        'MELDX_DEFAULT_XCLUDE=(".git" "dist folder" "-x")\n'
        'MELDX_RC_TEST="from $MELDX_RC_BASE"\n'
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.os, "environ", os.environ.copy())
    monkeypatch.setenv("MELDX_DEFAULT_XCLUDE", "-x old")
    monkeypatch.setenv("MELDX_RC_BASE", "config")
    monkeypatch.setattr(sys, "argv", ["meldx", "-x", "build", "project"])
    monkeypatch.setattr(cli, "get_filters", lambda: "@a(sbs) []")
    saved_filters = []
    monkeypatch.setattr(cli, "set_filters", saved_filters.append)
    real_run = subprocess.run
    meld_calls = []

    def run(command, **kwargs):
        if command[0] == "bash":
            return real_run(command, **kwargs)
        meld_calls.append((command, os.environ["MELDX_RC_TEST"]))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(cli.subprocess, "run", run)

    assert cli.main() == 0
    assert saved_filters == [
        "[('CLI Exclude', true, '{.git,dist folder,-x,build}')]",
        "@a(sbs) []",
    ]
    assert meld_calls == [(["meld", "project"], "from config")]


def test_main_handles_empty_exclusion_array(monkeypatch, tmp_path) -> None:
    (tmp_path / ".meldxrc").write_text("MELDX_DEFAULT_XCLUDE=()\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.os, "environ", os.environ.copy())
    monkeypatch.setenv("MELDX_DEFAULT_XCLUDE", "-x old")
    monkeypatch.setattr(sys, "argv", ["meldx", "project"])
    real_run = subprocess.run
    meld_calls = []

    def run(command, **kwargs):
        if command[0] == "bash":
            return real_run(command, **kwargs)
        meld_calls.append(command)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(cli.subprocess, "run", run)

    assert cli.main() == 0
    assert meld_calls == [["meld", "project"]]


def test_main_rejects_scalar_exclusions(monkeypatch, tmp_path, capfd) -> None:
    (tmp_path / ".meldxrc").write_text("MELDX_DEFAULT_XCLUDE='-x .git'\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["meldx"])

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 2
    assert "MELDX_DEFAULT_XCLUDE must be a Bash array" in capfd.readouterr().err


def test_main_reports_meldxrc_failure(monkeypatch, tmp_path, capsys) -> None:
    (tmp_path / ".meldxrc").write_text("exit 7\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["meldx"])

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 2
    assert "failed to source .meldxrc (exit status 7)" in capsys.readouterr().err
