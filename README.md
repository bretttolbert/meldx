# Meld Xclude

Launch Meld with temporary directory or file exclusions. Exclusions are added to Meld's filename filters for the duration of the Meld process, then the original filters are restored.

Meld is the official project maintained by [GNOME](https://gitlab.gnome.org/GNOME/meld.git). `meldx` is a separate, independent launcher project and is not affiliated with or endorsed by GNOME or the Meld project.

## Requirements

- Python 3.10 or newer
- GNOME Meld and `gsettings`
- Bash (for `.meldxrc` files)

## Install

```bash
uv venv
source .venv/bin/activate
uv pip install .
```

This installs the `meldx` command. You can also run the package with `python -m meldx`.

## Usage

```bash
meldx -x .venv -x dist -- ./project-a ./project-b
```

Pass each exclusion with `-x` or `--xclude`. Arguments after `--` are passed to Meld. With no exclusions, the command launches Meld directly.

If `.meldxrc` exists in the current directory, `meldx` sources it with Bash.
Set `MELDX_DEFAULT_XCLUDE` to an array of default exclusion patterns:

```bash
MELDX_DEFAULT_XCLUDE=(".git" "dist" ".jekyll-cache" "_site")
```

Defaults are combined with command-line exclusions, and duplicate patterns are
applied once. Bash arrays cannot be exported as environment variables, so set
this array in `.meldxrc`; inherited `MELDX_DEFAULT_XCLUDE` strings are ignored.
Other assignments in `.meldxrc` are exported to Meld and override inherited
environment variables.

The file is executed as shell code, so only use trusted `.meldxrc` files. A
failure while sourcing it stops the launch.

Use `meldx --help` to see the available options.

## License

This project is distributed under the GNU General Public License, version 3 only. See [LICENSE](LICENSE).

## Development

Install the project and pytest into the active environment, then run the test suite:

```bash
uv pip install -e "[dev]"
pytest
```