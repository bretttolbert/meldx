#!/usr/bin/env python3
import argparse
import ast
import os
import subprocess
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


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Launch Meld with temporary directory/file exclusions.",
        usage="%(prog)s [-x PATTERN ...] [-- MELD_ARGS ...]",
    )
    parser.add_argument(
        "-x",
        "--xclude",
        dest="exclude",
        action="append",
        default=[],
        help="Pattern to exclude (can be passed multiple times, e.g. -x .venv -x dist)",
    )
    default_excludes = []
    if Path(".meldxrc").is_file():
        try:
            result = subprocess.run(
                [
                    "bash",
                    "-c",
                    "unset MELDX_DEFAULT_XCLUDE; set -a; "
                    ". ./.meldxrc >&2 || exit $?; set +a; "
                    "declaration=$(declare -p MELDX_DEFAULT_XCLUDE 2>/dev/null); "
                    'if [[ -n "$declaration" && ! "$declaration" =~ ^declare\\ -[^[:space:]]*a ]]; then '
                    "echo 'MELDX_DEFAULT_XCLUDE must be a Bash array' >&2; exit 2; fi; "
                    "env -0 && printf '\\0' && "
                    'for pattern in "${MELDX_DEFAULT_XCLUDE[@]}"; do printf \'%s\\0\' "$pattern"; done',
                ],
                stdout=subprocess.PIPE,
                env=os.environ.copy(),
                check=True,
            )
        except subprocess.CalledProcessError as err:
            parser.error(f"failed to source .meldxrc (exit status {err.returncode})")
        environment, separator, patterns = result.stdout.partition(b"\0\0")
        if not separator:
            parser.error("failed to read environment and exclusions from .meldxrc")
        for entry in environment.split(b"\0"):
            if entry:
                name, value = os.fsdecode(entry).split("=", 1)
                os.environ[name] = value
        if patterns:
            default_excludes = [
                os.fsdecode(pattern) for pattern in patterns[:-1].split(b"\0")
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
