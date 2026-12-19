#!/usr/bin/env python3
import argparse
import ast
import hashlib
import os
import subprocess
import sys
from pathlib import Path

SCHEMA = "org.gnome.meld"
KEY = "filename-filters"


class _GVariantBooleanConverter(ast.NodeTransformer):
    def visit_Name(self, node: ast.Name) -> ast.AST:
        if node.id in {"true", "false"}:
            return ast.copy_location(ast.Constant(value=node.id == "true"), node)
        return node


def get_filters() -> str:
    res = subprocess.run(
        ["gsettings", "get", SCHEMA, KEY],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def set_filters(value: str) -> None:
    subprocess.run(
        ["gsettings", "set", SCHEMA, KEY, value],
        check=True,
    )


def format_gvariant(filters: list[tuple[str, bool, str]]) -> str:
    if not filters:
        return "@a(sbs) []"
    items = [
        f"({repr(name)}, {'true' if active else 'false'}, {repr(pattern)})"
        for name, active, pattern in filters
    ]
    return f"[{', '.join(items)}]"


def parse_filters(raw: str) -> list[tuple[str, bool, str]]:
    clean_raw = raw.removeprefix("@a(sbs) ")
    expression = ast.parse(clean_raw, mode="eval")
    expression = _GVariantBooleanConverter().visit(expression)
    return ast.literal_eval(expression)


def approval_path(config: Path, contents: bytes) -> Path:
    data_home = os.environ.get("XDG_DATA_HOME", "")
    if not data_home or not Path(data_home).is_absolute():
        data_home = str(Path.home() / ".local" / "share")
    digest = hashlib.sha256(
        os.fsencode(config.resolve()) + b"\0" + contents
    ).hexdigest()
    return Path(data_home) / "meldx" / "allow" / digest


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Launch Meld with temporary directory/file exclusions.",
        usage="%(prog)s allow | %(prog)s [-x PATTERN ...] [-- MELD_ARGS ...]",
    )
    parser.add_argument(
        "-x",
        "--xclude",
        dest="exclude",
        action="append",
        default=[],
        help="Pattern to exclude (can be passed multiple times, e.g. -x .venv -x dist)",
    )
    config = Path(".meldxrc")
    allowing = sys.argv[1:2] == ["allow"]
    if allowing and len(sys.argv) != 2:
        parser.error("meldx allow does not accept arguments")
    if allowing and not config.is_file():
        parser.error("no .meldxrc found in the current directory")
    if config.is_file():
        try:
            contents = config.read_bytes()
            approval = approval_path(config, contents)
            if allowing:
                approval.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                approval.touch(mode=0o600, exist_ok=True)
                print(f"meldx: allowed {config.resolve()}")
                return 0
            if not approval.is_file():
                print(
                    "meldx: .meldxrc is not approved; run 'meldx allow' to allow it",
                    file=sys.stderr,
                )
                return 1
        except OSError as err:
            parser.error(f"cannot read or approve .meldxrc: {err}")
        try:
            result = subprocess.run(
                [
                    "bash",
                    "-c",
                    "set -a; "
                    ". /dev/stdin >&2 || exit $?; set +a; "
                    "declaration=$(declare -p MELDX_DEFAULT_XCLUDE 2>/dev/null); "
                    'if [[ "$declaration" =~ ^declare\\ -[^[:space:]]*[aA] ]]; then '
                    "echo 'MELDX_DEFAULT_XCLUDE must be a colon-separated string' >&2; exit 2; fi; "
                    "env -0",
                ],
                input=contents,
                stdout=subprocess.PIPE,
                env=os.environ.copy(),
                check=True,
            )
        except subprocess.CalledProcessError as err:
            parser.error(f"failed to source .meldxrc (exit status {err.returncode})")
        for entry in result.stdout.split(b"\0"):
            if entry:
                name, value = os.fsdecode(entry).split("=", 1)
                os.environ[name] = value
    default_excludes = [
        pattern
        for pattern in os.environ.get("MELDX_DEFAULT_XCLUDE", "").split(":")
        if pattern
    ]
    args, meld_args = parser.parse_known_args()
    if "--" in meld_args:
        meld_args.remove("--")
    args.exclude = list(dict.fromkeys([*default_excludes, *args.exclude]))

    if not args.exclude:
        return subprocess.run(["meld", *meld_args]).returncode

    orig_raw = get_filters()

    filters = parse_filters(orig_raw)

    # Combine patterns into a single brace-expanded rule if multiple are given
    pattern = (
        f"{{{','.join(args.exclude)}}}" if len(args.exclude) > 1 else args.exclude[0]
    )
    filters.append(("CLI Exclude", True, pattern))

    try:
        set_filters(format_gvariant(filters))
        return subprocess.run(["meld", *meld_args]).returncode
    finally:
        set_filters(orig_raw)
