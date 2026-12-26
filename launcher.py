#!/usr/bin/env python3
"""Create and browse desktop application launchers."""

import configparser
import os
from pathlib import Path
import re
import shlex
import shutil
import sys
import tempfile

LOGO = r"""
 _                          _     ____             _
| |    __ _ _   _ _ __   ___| |__ |  _ \  ___  ___| | __
| |   / _` | | | | '_ \ / __| '_ \| | | |/ _ \/ __| |/ /
| |__| (_| | |_| | | | | (__| | | | |_| |  __/ (__|   <
|_____\__,_|\__,_|_| |_|\___|_| |_|____/ \___|\___|_|\_\
"""


class BackToHome(Exception):
    pass


def desktop_value(value):
    return (value.replace("\\", "\\\\")
            .replace("\n", "\\n")
            .replace("\t", "\\t")
            .replace("\r", "\\r"))


def exec_argument(value):
    # Exec quoting and desktop-entry value escaping are separate layers.
    value = value.replace("%", "%%")
    for character in ('\\', '"', '`', '$'):
        value = value.replace(character, "\\" + character)
    return desktop_value('"' + value + '"')


def desktop_entry(name, executable, arguments, icon, terminal):
    command_parts = [executable, *arguments]
    if "%" in executable:
        command_parts = ["/usr/bin/env", "--", *command_parts]
    command = " ".join(exec_argument(arg) for arg in command_parts)
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        "Name=" + desktop_value(name),
        "Exec=" + command,
        "Terminal=" + ("true" if terminal else "false"),
    ]
    if icon:
        lines.append("Icon=" + desktop_value(icon))
    return "\n".join(lines) + "\n"


def application_directory():
    data_home = os.environ.get("XDG_DATA_HOME", "")
    if not data_home or not os.path.isabs(data_home):
        data_home = str(Path.home() / ".local" / "share")
    return Path(data_home) / "applications"


def system_application_directories():
    data_dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    directories = []
    for data_dir in data_dirs.split(":"):
        if os.path.isabs(data_dir):
            directory = Path(data_dir) / "applications"
            if directory not in directories:
                directories.append(directory)
    return directories


def launcher_entries(directories):
    entries = []
    for directory in directories:
        for path in sorted(directory.rglob("*.desktop")):
            parser = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                with path.open(encoding="utf-8") as file:
                    parser.read_file(file)
                name = parser.get("Desktop Entry", "Name", fallback=path.stem)
            except (OSError, UnicodeError, configparser.Error):
                name = path.stem
            entries.append((name, path))
    return entries


def display_text(text):
    return "".join(character if character.isprintable() else "?" for character in str(text))


def show_launchers():
    while True:
        print("\nExisting launchers\n  1. User launchers\n  2. System launchers\n  0. Back")
        choice = prompt("Choose an option: ").lower()
        if choice in ("0", "b", ":back"):
            return
        if choice not in ("1", "2"):
            print("Choose 1, 2, or 0.")
            continue
        directories = [application_directory()] if choice == "1" else system_application_directories()
        entries = launcher_entries(directories)
        print("\nUser launchers:" if choice == "1" else "\nSystem launchers:")
        if not entries:
            print("  No launchers found.")
        for name, path in entries:
            print(f"  {display_text(name)}\n    {display_text(path)}")
        prompt("\nPress Enter to go back: ")


def launcher_filename(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return (slug or "application") + ".desktop"


def path_completions(text):
    directory, prefix = os.path.split(text)
    try:
        with os.scandir(os.path.expanduser(directory or ".")) as entries:
            return sorted(
                os.path.join(directory, entry.name) + ("/" if entry.is_dir() else "")
                for entry in entries if entry.name.startswith(prefix)
            )
    except OSError:
        return []


def prompt(message, required=False, complete_path=False, allow_back=False):
    if complete_path and sys.stdin.isatty() and sys.stdout.isatty():
        try:
            from prompt_toolkit import prompt as menu_prompt
            from prompt_toolkit.completion import Completer, Completion
            from prompt_toolkit.filters import completion_is_selected
            from prompt_toolkit.key_binding import KeyBindings
        except ImportError as error:
            raise RuntimeError(
                "Path completion requires prompt_toolkit. "
                "Follow the setup instructions in README.md."
            ) from error

        class PathCompleter(Completer):
            def get_completions(self, document, complete_event):
                text = document.text_before_cursor
                for match in path_completions(text):
                    display = os.path.basename(match.rstrip("/"))
                    if match.endswith("/"):
                        display += "/"
                    yield Completion(match, start_position=-len(text), display=display)

        bindings = KeyBindings()

        @bindings.add("tab", filter=completion_is_selected, eager=True)
        def accept_completion(event):
            buffer = event.current_buffer
            buffer.apply_completion(buffer.complete_state.current_completion)

        def read_value():
            return menu_prompt(
                message, completer=PathCompleter(), complete_while_typing=False,
                key_bindings=bindings,
            )
    else:
        def read_value():
            return input(message)

    while True:
        value = read_value().strip()
        if allow_back and value.lower() == ":back":
            raise BackToHome
        if required and not value:
            print("A value is required.")
        elif any(ord(character) < 32 or ord(character) == 127 for character in value):
            print("Control characters are not supported.")
        else:
            return value


def prompt_executable():
    while True:
        value = prompt(
            "Executable path or command (Tab to complete): ",
            required=True, complete_path=True, allow_back=True,
        )
        expanded = os.path.expanduser(value)
        found = shutil.which(expanded)
        if found:
            path = str(Path(found).resolve())
            if "=" not in path:
                return path
            print("The executable path cannot contain '='.")
        else:
            print("Enter an existing executable file or a command on PATH.")


def prompt_arguments():
    while True:
        value = prompt("Arguments (optional, shell-style quoting): ", allow_back=True)
        try:
            return shlex.split(value)
        except ValueError as error:
            print(f"Invalid arguments: {error}")


def prompt_icon():
    while True:
        value = prompt(
            "Icon name or file path (optional, Tab to complete): ",
            complete_path=True, allow_back=True,
        )
        if not value:
            return ""
        if "/" not in value and not value.startswith("~"):
            return value
        path = Path(value).expanduser().resolve()
        if path.is_file():
            return str(path)
        print("Enter an existing icon file or an icon theme name.")


def confirm(message, default=False):
    suffix = " [Y/n]: " if default else " [y/N]: "
    while True:
        answer = prompt(message + suffix, allow_back=True).lower()
        if not answer:
            return default
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please answer yes or no.")


def write_entry(path, contents, overwrite=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not overwrite:
        with path.open("x", encoding="utf-8") as file:
            file.write(contents)
        return
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as file:
            temporary = Path(file.name)
            file.write(contents)
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def create_launcher():
    print("\nCreate a desktop launcher (type :back to return home)")
    name = prompt("Application name: ", required=True, allow_back=True)
    executable = prompt_executable()
    arguments = prompt_arguments()
    icon = prompt_icon()
    terminal = confirm("Run in a terminal?")
    entry = desktop_entry(name, executable, arguments, icon, terminal)
    path = application_directory() / launcher_filename(name)
    print(f"\nDestination: {path}\n\n{entry}")
    if not confirm("Create this launcher?"):
        print("Cancelled.")
        return
    overwrite = os.path.lexists(path)
    if overwrite and not confirm("A launcher already exists. Replace it?"):
        print("Cancelled; existing launcher was not changed.")
        return
    write_entry(path, entry, overwrite)
    print(f"Created {path}")


def main():
    print(LOGO)
    try:
        while True:
            print("\nHome\n  1. Add new launcher\n  2. Show existing launchers\n  q. Quit")
            choice = prompt("Choose an option: ").lower()
            if choice == "q":
                return 0
            if choice == "1":
                try:
                    create_launcher()
                except BackToHome:
                    print("Returned to home.")
                except (OSError, RuntimeError) as error:
                    print(f"Could not create launcher: {error}", file=sys.stderr)
            elif choice == "2":
                show_launchers()
            else:
                print("Choose 1, 2, or q.")
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
