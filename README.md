# LaunchDeck

This project will not be maintained but it works since it's basic wrapper of creating launcher for a binarie.

Install for the current user:

```sh
./install.sh
```

This installs `launchdeck` to `~/.local/bin` and the application and its
Python environment to `~/.local/share/launchdeck`. Run `launchdeck` if
`~/.local/bin` is on your `PATH`, or use `~/.local/bin/launchdeck`.
The installer requires Python 3 and either `uv` or `python3-venv`, and
downloads the dependencies. Run it again to update the installation.

To uninstall, run `./uninstall.sh`. It removes the installed command and
`~/.local/share/launchdeck` directory, but leaves created desktop launchers
untouched.

To run from this source directory instead, set up a local Python environment:

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

On Pop!_OS, install `python3-venv` if the `venv` command reports that
`ensurepip` is unavailable. Alternatively, with `uv` installed:

```sh
python3 -m venv --without-pip .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

Create a per-user desktop application launcher for an executable:

```sh
./launcher
```

Choose **Add new launcher** or **Show existing launchers** from the home
screen. Existing launchers can be viewed separately for the current user or
the system's `$XDG_DATA_DIRS` locations. Return from the list with Enter and
select Back; type `:back` during launcher creation to return home.

Enter an executable path or command on `PATH`; press Tab to open the path
completion menu, use the arrow keys to select a match, and press Tab to accept
it without leaving the prompt. Press Tab again to browse a selected directory.
Optional arguments use
shell-style quoting, but no shell is run. The icon can be an icon theme name
or a path to an image file; icon paths use the same Tab completion. The wizard
previews the entry and asks before creating or replacing it.

Launchers are saved in `$XDG_DATA_HOME/applications`, or
`~/.local/share/applications` when `XDG_DATA_HOME` is unset or not absolute.
They should appear in COSMIC's application launcher. If a new launcher does not
appear immediately, try logging out and back in.

Run the tests with:

```sh
.venv/bin/python -m unittest -v
```

## License

GPL-2.0-only. See the [LICENSE](LICENSE) file.
