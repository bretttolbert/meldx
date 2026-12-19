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

The environment variable `MELDX_DEFAULT_XCLUDE` may optionally be used to set colon-separated default exclusion patterns:

```bash
export MELDX_DEFAULT_XCLUDE=".git:dist:.jekyll-cache:_site"
```

An alias may optionally be used to make regular `meld` commands use the wrapper:

```bash
alias meld="meldx --"
```

Add alias and/or `MELDX_DEFAULT_XCLUDE` to your `~/.bashrc` file to make it permanent (close and re-open your shell to reload `~/.bashrc`).

If `.meldxrc` exists in the current directory, `meldx` can source it with Bash
after it has been approved. It can set `MELDX_DEFAULT_XCLUDE` using the same format:

```console
$ cat .meldxrc
export MELDX_DEFAULT_XCLUDE=".git:dist:.jekyll-cache:_site"
```

Review the file and run `meldx allow` in its directory to approve it. An
unapproved or changed file blocks the launch until it is approved. Approvals
are specific to the file's location and contents and are stored in
`~/.local/share/meldx/allow/`, or `$XDG_DATA_HOME/meldx/allow/` when set.

The value in `.meldxrc` overrides the exported default, even when empty.
Defaults are combined with command-line exclusions, and duplicate patterns are
applied once. Empty entries are ignored; spaces within patterns are preserved.
Other assignments in `.meldxrc` are exported to Meld and override inherited
environment variables.

The file is executed as shell code, so only approve trusted `.meldxrc` files.
Approval does not cover commands or other files referenced by it. A failure while
sourcing it stops the launch.

Use `meldx --help` to see the available options.

## License

This project is distributed under the GNU General Public License, version 3 only. See [LICENSE](LICENSE).

## Development

Install the project and pytest into the active environment, then run the test suite:

```bash
uv pip install -e "[dev]"
pytest
```