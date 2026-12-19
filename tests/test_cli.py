import os
import subprocess
import sys
from types import SimpleNamespace

import meldx.cli as cli
import pytest
from meldx.cli import parse_filters


def approve_config(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(sys, "argv", ["meldx", "allow"])
    assert cli.main() == 0


def test_parse_filters_converts_booleans_and_preserves_strings() -> None:
    raw = "[('Enabled', true, 'true'), ('Disabled', false, 'false')]"

    assert parse_filters(raw) == [
        ("Enabled", True, "true"),
        ("Disabled", False, "false"),
    ]


def test_parse_empty_gvariant_filter_array() -> None:
    assert parse_filters("@a(sbs) []") == []


def test_main_blocks_unapproved_meldxrc(monkeypatch, tmp_path, capsys) -> None:
    (tmp_path / ".meldxrc").write_text("touch executed\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(sys, "argv", ["meldx", "project"])
    real_run = subprocess.run

    def run(command, **kwargs):
        if command[0] == "bash":
            return real_run(command, **kwargs)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(cli.subprocess, "run", run)

    assert cli.main() != 0
    assert "meldx allow" in capsys.readouterr().err
    assert not (tmp_path / "executed").exists()


def test_allow_requires_config(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["meldx", "allow"])

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 2
    assert "no .meldxrc found" in capsys.readouterr().err


def test_allow_requires_reapproval_after_changes(monkeypatch, tmp_path, capsys) -> None:
    config = tmp_path / ".meldxrc"
    config.write_text("touch executed\n")
    monkeypatch.chdir(tmp_path)
    approve_config(monkeypatch, tmp_path)
    assert len(list((tmp_path / "data" / "meldx" / "allow").iterdir())) == 1
    assert not (tmp_path / "executed").exists()
    config.write_text("touch executed\n# changed\n")
    monkeypatch.setattr(sys, "argv", ["meldx", "project"])

    assert cli.main() == 1
    assert "meldx allow" in capsys.readouterr().err
    assert not (tmp_path / "executed").exists()


def test_changed_config_can_be_reapproved(monkeypatch, tmp_path) -> None:
    config = tmp_path / ".meldxrc"
    config.write_text('MELDX_RC_TEST="before"\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.os, "environ", os.environ.copy())
    monkeypatch.delenv("MELDX_DEFAULT_XCLUDE", raising=False)
    approve_config(monkeypatch, tmp_path)
    config.write_text('MELDX_RC_TEST="after"\n')
    approve_config(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["meldx", "project"])
    real_run = subprocess.run

    def run(command, **kwargs):
        if command[0] == "bash":
            return real_run(command, **kwargs)
        assert os.environ["MELDX_RC_TEST"] == "after"
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(cli.subprocess, "run", run)

    assert cli.main() == 0


def test_approval_is_specific_to_config_location(monkeypatch, tmp_path, capsys) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    (first / ".meldxrc").write_text("touch executed\n")
    (second / ".meldxrc").write_text("touch executed\n")
    monkeypatch.chdir(first)
    approve_config(monkeypatch, tmp_path)
    monkeypatch.chdir(second)
    monkeypatch.setattr(sys, "argv", ["meldx", "project"])

    assert cli.main() == 1
    assert "meldx allow" in capsys.readouterr().err
    assert not (second / "executed").exists()


def test_approval_uses_default_data_directory(monkeypatch, tmp_path) -> None:
    (tmp_path / ".meldxrc").write_text('MELDX_RC_TEST="approved"\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setattr(sys, "argv", ["meldx", "allow"])

    assert cli.main() == 0
    assert len(list((tmp_path / ".local" / "share" / "meldx" / "allow").iterdir())) == 1


def test_main_sources_only_approved_snapshot(monkeypatch, tmp_path) -> None:
    config = tmp_path / ".meldxrc"
    config.write_text('MELDX_RC_TEST="approved"\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.os, "environ", os.environ.copy())
    monkeypatch.delenv("MELDX_DEFAULT_XCLUDE", raising=False)
    approve_config(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["meldx", "project"])
    real_run = subprocess.run

    def run(command, **kwargs):
        if command[0] == "bash":
            config.write_text("touch executed\n")
            return real_run(command, **kwargs)
        assert os.environ["MELDX_RC_TEST"] == "approved"
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(cli.subprocess, "run", run)

    assert cli.main() == 0
    assert not (tmp_path / "executed").exists()


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (".git", ".git"),
        (".git:dist:.jekyll-cache:_site", "{.git,dist,.jekyll-cache,_site}"),
        (":.git::dist folder:", "{.git,dist folder}"),
    ],
)
def test_main_uses_exported_default_exclusion(
    monkeypatch, tmp_path, value, expected
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MELDX_DEFAULT_XCLUDE", value)
    monkeypatch.setattr(sys, "argv", ["meldx", "--", "private/", "public/"])
    monkeypatch.setattr(cli, "get_filters", lambda: "@a(sbs) []")
    saved_filters = []
    meld_calls = []
    monkeypatch.setattr(cli, "set_filters", saved_filters.append)
    monkeypatch.setattr(
        cli.subprocess,
        "run",
        lambda command, **kwargs: meld_calls.append(command)
        or SimpleNamespace(returncode=0),
    )

    assert cli.main() == 0
    assert saved_filters == [f"[('CLI Exclude', true, '{expected}')]", "@a(sbs) []"]
    assert meld_calls == [["meld", "private/", "public/"]]


def test_main_uses_exported_default_when_meldxrc_has_no_default(
    monkeypatch, tmp_path
) -> None:
    (tmp_path / ".meldxrc").write_text('MELDX_RC_TEST="configured"\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.os, "environ", os.environ.copy())
    approve_config(monkeypatch, tmp_path)
    monkeypatch.setenv("MELDX_DEFAULT_XCLUDE", ".git")
    monkeypatch.setattr(sys, "argv", ["meldx", "project"])
    monkeypatch.setattr(cli, "get_filters", lambda: "@a(sbs) []")
    saved_filters = []
    monkeypatch.setattr(cli, "set_filters", saved_filters.append)
    real_run = subprocess.run

    def run(command, **kwargs):
        if command[0] == "bash":
            return real_run(command, **kwargs)
        assert os.environ["MELDX_RC_TEST"] == "configured"
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(cli.subprocess, "run", run)

    assert cli.main() == 0
    assert saved_filters == ["[('CLI Exclude', true, '.git')]", "@a(sbs) []"]


def test_main_ignores_empty_exported_defaults(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MELDX_DEFAULT_XCLUDE", "::")
    monkeypatch.setattr(sys, "argv", ["meldx"])
    meld_calls = []
    monkeypatch.setattr(
        cli.subprocess,
        "run",
        lambda command, **kwargs: meld_calls.append(command)
        or SimpleNamespace(returncode=0),
    )

    assert cli.main() == 0
    assert meld_calls == [["meld"]]


def test_main_merges_default_exclusions_and_removes_duplicates(
    monkeypatch, tmp_path
) -> None:
    (tmp_path / ".meldxrc").write_text('MELDX_DEFAULT_XCLUDE=".git:dist"\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.os, "environ", os.environ.copy())
    approve_config(monkeypatch, tmp_path)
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
        'MELDX_DEFAULT_XCLUDE=".git:dist folder:-x"\n'
        'MELDX_RC_TEST="from $MELDX_RC_BASE"\n'
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.os, "environ", os.environ.copy())
    approve_config(monkeypatch, tmp_path)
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


def test_main_handles_empty_exclusion_string(monkeypatch, tmp_path) -> None:
    (tmp_path / ".meldxrc").write_text('MELDX_DEFAULT_XCLUDE=""\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.os, "environ", os.environ.copy())
    approve_config(monkeypatch, tmp_path)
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


def test_main_rejects_array_exclusions(monkeypatch, tmp_path, capfd) -> None:
    (tmp_path / ".meldxrc").write_text('MELDX_DEFAULT_XCLUDE=(".git" "dist")\n')
    monkeypatch.chdir(tmp_path)
    approve_config(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["meldx"])

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 2
    assert (
        "MELDX_DEFAULT_XCLUDE must be a colon-separated string"
        in capfd.readouterr().err
    )


def test_main_reports_meldxrc_failure(monkeypatch, tmp_path, capsys) -> None:
    (tmp_path / ".meldxrc").write_text("exit 7\n")
    monkeypatch.chdir(tmp_path)
    approve_config(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "argv", ["meldx"])

    with pytest.raises(SystemExit) as exc:
        cli.main()

    assert exc.value.code == 2
    assert "failed to source .meldxrc (exit status 7)" in capsys.readouterr().err
