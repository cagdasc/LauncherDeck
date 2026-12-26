import fcntl
import importlib.util
import os
from pathlib import Path
import pty
import select
import struct
import subprocess
import tempfile
import termios
import time
import unittest
from unittest import mock

import launcher


class LauncherTests(unittest.TestCase):
    def test_exec_argument_escapes_desktop_and_exec_syntax(self):
        self.assertEqual(
            launcher.exec_argument('a b\\c"$`%f'),
            '"a b\\\\\\\\c\\\\"\\\\$\\\\`%%f"',
        )

    def test_entry_contains_expected_fields(self):
        self.assertEqual(
            launcher.desktop_entry("My App", "/tmp/my app", ["--title", "hello world"], "", True),
            '[Desktop Entry]\nType=Application\nName=My App\n'
            'Exec="/tmp/my app" "--title" "hello world"\nTerminal=true\n',
        )

    def test_percent_in_executable_uses_env(self):
        entry = launcher.desktop_entry("App", "/tmp/app%1", ["100%"], "", False)
        self.assertIn('Exec="/usr/bin/env" "--" "/tmp/app%%1" "100%%"\n', entry)

    def test_data_home_must_be_absolute(self):
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": "relative"}):
            self.assertEqual(
                launcher.application_directory(), Path.home() / ".local/share/applications"
            )

    def test_path_completion_handles_directories_spaces_and_home(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "app folder").mkdir()
            (root / "app file").touch()
            with mock.patch.dict(os.environ, {"HOME": directory}):
                self.assertEqual(
                    launcher.path_completions("~/app"),
                    ["~/app file", "~/app folder/"],
                )
                self.assertEqual(launcher.path_completions("~/missing/path"), [])

    def test_write_never_overwrites_without_permission(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "applications" / "test.desktop"
            launcher.write_entry(path, "old")
            with self.assertRaises(FileExistsError):
                launcher.write_entry(path, "new")
            self.assertEqual(path.read_text(), "old")
            launcher.write_entry(path, "new", overwrite=True)
            self.assertEqual(path.read_text(), "new")

    def test_installer_creates_runnable_command_and_can_update(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / "tools"
            tools.mkdir()
            uv = tools / "uv"
            uv.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$UV_CALL_LOG"\n')
            uv.chmod(0o755)
            environment = {
                **os.environ, "HOME": str(root), "PATH": f"{tools}:{os.environ['PATH']}",
                "UV_CALL_LOG": str(root / "uv.log"),
            }
            installer = Path(launcher.__file__).resolve().with_name("install.sh")
            for _ in range(2):
                subprocess.run([str(installer)], env=environment, capture_output=True, check=True)
            command = root / ".local/bin/launchdeck"
            result = subprocess.run(
                [str(command)], input="q\n", text=True, capture_output=True,
                cwd=root, env=environment, check=True,
            )
            self.assertIn("Add new launcher", result.stdout)
            self.assertTrue((root / ".local/share/launchdeck/launcher.py").is_file())
            self.assertIn("requirements.txt", (root / "uv.log").read_text())

    def test_installer_does_not_replace_unrelated_command(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            command = root / ".local/bin/launchdeck"
            command.parent.mkdir(parents=True)
            command.write_text("existing command")
            installer = Path(launcher.__file__).resolve().with_name("install.sh")
            result = subprocess.run(
                [str(installer)], env={**os.environ, "HOME": str(root)},
                text=True, capture_output=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(command.read_text(), "existing command")
            self.assertIn("Refusing to overwrite", result.stderr)

    def test_uninstaller_removes_installation_but_preserves_desktop_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / "tools"
            tools.mkdir()
            uv = tools / "uv"
            uv.write_text("#!/bin/sh\nexit 0\n")
            uv.chmod(0o755)
            environment = {
                **os.environ, "HOME": str(root), "PATH": f"{tools}:{os.environ['PATH']}",
            }
            scripts = Path(launcher.__file__).resolve().parent
            subprocess.run([str(scripts / "install.sh")], env=environment, capture_output=True, check=True)
            desktop = root / ".local/share/applications/example.desktop"
            desktop.parent.mkdir(parents=True)
            desktop.write_text("[Desktop Entry]\nName=Example\n")
            uninstall = [str(scripts / "uninstall.sh")]
            for _ in range(2):
                subprocess.run(uninstall, env=environment, capture_output=True, check=True)
            self.assertFalse((root / ".local/bin/launchdeck").exists())
            self.assertFalse((root / ".local/share/launchdeck").exists())
            self.assertTrue(desktop.is_file())

    def test_uninstaller_refuses_unrecognized_targets_without_partial_removal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = root / ".local/share/launchdeck"
            app.mkdir(parents=True)
            marker = app / ".launchdeck-install"
            marker.touch()
            command = root / ".local/bin/launchdeck"
            command.parent.mkdir(parents=True)
            command.write_text("unrelated command")
            script = Path(launcher.__file__).resolve().with_name("uninstall.sh")
            result = subprocess.run(
                [str(script)], env={**os.environ, "HOME": str(root)},
                text=True, capture_output=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Refusing to remove", result.stderr)
            self.assertTrue(marker.exists())
            self.assertEqual(command.read_text(), "unrelated command")

    def test_interactive_creation_cancellation_and_collision(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            executable = root / "example app"
            executable.write_text("#!/bin/sh\nexit 0\n")
            executable.chmod(0o755)
            environment = {**os.environ, "XDG_DATA_HOME": str(root / "data")}
            script = str(Path(launcher.__file__).resolve().with_name("launcher"))

            def run(answers):
                return subprocess.run(
                    [script], input=answers, text=True,
                    capture_output=True, env=environment, cwd=root, check=True,
                )

            answers = f'My App\n{executable}\n--title "hello world"\n\nn\n'
            path = root / "data/applications/my-app.desktop"
            run("1\n" + answers + "n\nq\n")
            self.assertFalse(path.exists())
            run("1\n" + answers + "y\nq\n")
            original = path.read_text()
            self.assertIn(f'Exec="{executable}" "--title" "hello world"', original)
            run("1\n" + answers + "y\nn\nq\n")
            self.assertEqual(path.read_text(), original)
            run("1\n" + answers + "y\ny\nq\n")
            self.assertEqual(path.read_text(), original)

    def test_home_lists_user_and_system_launchers_and_returns(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            user = root / "user/applications"
            system = root / "system/applications/nested"
            user.mkdir(parents=True)
            system.mkdir(parents=True)
            (user / "personal.desktop").write_text("[Desktop Entry]\nName=Personal\n")
            (system / "shared.desktop").write_text("[Desktop Entry]\nName=Shared 100%\n")
            (system / "broken.desktop").write_text("not a desktop entry")
            environment = {
                **os.environ, "XDG_DATA_HOME": str(root / "user"),
                "XDG_DATA_DIRS": f"relative:{root / 'system'}:{root / 'system'}",
            }
            script = str(Path(launcher.__file__).resolve().with_name("launcher"))
            result = subprocess.run(
                [script], input="2\n1\n\n2\n\n0\n1\nExample\n:back\nq\n",
                text=True, capture_output=True, env=environment, check=True,
            )
            user_list = result.stdout.split("User launchers:", 1)[1].split("Press Enter", 1)[0]
            system_list = result.stdout.split("System launchers:", 1)[1].split("Press Enter", 1)[0]
            self.assertIn("Personal", user_list)
            self.assertNotIn("Shared 100%", user_list)
            self.assertIn("Shared 100%", system_list)
            self.assertIn("broken", system_list)
            self.assertNotIn("Personal", system_list)
            self.assertEqual(system_list.count("Shared 100%"), 1)
            self.assertIn("Returned to home.", result.stdout)

    @unittest.skipUnless(importlib.util.find_spec("prompt_toolkit"), "prompt_toolkit not installed")
    def test_completion_menu_selects_with_arrow_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            apps = root / "apps"
            apps.mkdir()
            icons = root / "icons"
            icons.mkdir()
            (root / "other").mkdir()
            for name in ("alpha app", "beta app"):
                executable = apps / name
                executable.write_text("#!/bin/sh\nexit 0\n")
                executable.chmod(0o755)
            for name in ("blue icon.png", "red icon.png"):
                (icons / name).touch()
            master, slave = pty.openpty()
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 100, 0, 0))
            environment = {**os.environ, "XDG_DATA_HOME": str(root / "data"), "TERM": "xterm"}
            script = str(Path(launcher.__file__).resolve().with_name("launcher"))
            process = subprocess.Popen(
                [script], stdin=slave, stdout=slave, stderr=slave, env=environment,
            )
            os.close(slave)
            output = b""

            def expect(text):
                nonlocal output
                deadline = time.monotonic() + 6
                while text not in output and time.monotonic() < deadline:
                    if select.select([master], [], [], 0.1)[0]:
                        chunk = os.read(master, 65536)
                        output += chunk
                        if b"\x1b[6n" in chunk:
                            os.write(master, b"\x1b[1;1R")
                self.assertIn(text, output)
                output = output[output.index(text) + len(text):]

            try:
                expect(b"Choose an option: ")
                os.write(master, b"1\n")
                expect(b"Application name: ")
                os.write(master, b"Test\n")
                expect(b"Tab to complete):")
                os.write(master, os.fsencode(str(root) + "/") + b"\t")
                expect(b"apps/")
                expect(b"other/")
                os.write(master, b"\x1b[B\t")
                expect(b"apps/")
                os.write(master, b"\t")
                expect(b"alpha app")
                expect(b"beta app")
                os.write(master, b"\x1b[B\x1b[B\t\r")
                expect(b"Arguments (optional")
                os.write(master, b"\n")
                expect(b"Tab to complete):")
                os.write(master, os.fsencode(str(icons) + "/") + b"\t")
                expect(b"blue icon.png")
                expect(b"red icon.png")
                os.write(master, b"\x1b[B\x1b[B\t\r")
                expect(b"Run in a terminal?")
                os.write(master, b"n\ny\n")
                expect(b"Choose an option: ")
                os.write(master, b"q\n")
                self.assertEqual(process.wait(timeout=5), 0)
                entry = (root / "data/applications/test.desktop").read_text()
                self.assertIn(str(apps / "beta app"), entry)
                self.assertIn(f"Icon={icons / 'red icon.png'}", entry)
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait()
                os.close(master)


if __name__ == "__main__":
    unittest.main()
