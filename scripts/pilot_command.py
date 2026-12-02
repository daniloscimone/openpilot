"""Register a real per-user pilot command without overwriting other installations."""
import os
import shlex
import shutil
from pathlib import Path


def directory():
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "openpilot/bin"
    return Path.home() / ".local/bin"


def command_path():
    return directory() / ("pilot.cmd" if os.name == "nt" else "pilot")


def content(root, profile):
    env = root / f".venv-openpilot-{profile}"
    if os.name == "nt":
        # CMD expands percent signs even inside quotes. Reject them rather than
        # creating a command that might point outside this checkout.
        if any(char in str(root) for char in '%"!^&|<>\r\n'):
            raise ValueError("Unsupported characters in the Windows checkout path.")
        return ("@echo off\r\nsetlocal DisableDelayedExpansion\r\n"
                f'set "OPENPILOT_TUI={root / "apps/tui/src/index.ts"}"\r\n'
                f'set "PATH={env / "Scripts"};%PATH%"\r\n'
                f'"{env / "Scripts/python.exe"}" -m openpilot.cli %*\r\n'
                "exit /b %errorlevel%\r\n").encode("utf-8")
    bindir = shlex.quote(str(env / "bin"))
    python = shlex.quote(str(env / "bin/python"))
    tui = shlex.quote(str(root / "apps/tui/src/index.ts"))
    return (f"#!/bin/sh\nexport PATH={bindir}:\"$PATH\"\n"
            f"export OPENPILOT_TUI={tui}\nexec {python} -m openpilot.cli \"$@\"\n").encode()


def check(root, profile):
    path = command_path()
    expected = content(root, profile)
    if os.path.lexists(path) and (path.is_symlink() or not path.is_file() or path.read_bytes() != expected):
        raise ValueError(f"Existing launcher {path} belongs to another installation. It was left unchanged.")
    other = shutil.which("pilot")
    if other and Path(other).resolve() != path.resolve():
        raise ValueError(f"Existing pilot command at {other} was left unchanged.")
    return path, expected


def path_registration():
    folder = directory()
    if os.name == "nt":
        import winreg

        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0,
                                winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
            try:
                value, kind = winreg.QueryValueEx(key, "Path")
            except FileNotFoundError:
                value, kind = "", winreg.REG_EXPAND_SZ
            if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
                raise ValueError("User PATH registry value is not a string.")
            if str(folder).casefold() not in {os.path.expandvars(p).casefold() for p in value.split(";")}:
                winreg.SetValueEx(key, "Path", 0, kind, ";".join(filter(None, (value, str(folder)))))
        # Notify Windows Explorer and other programs that the user environment changed.
        import ctypes
        from ctypes import wintypes

        result = ctypes.c_size_t()
        send = ctypes.windll.user32.SendMessageTimeoutW
        send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPCWSTR,
                         wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
        send(0xffff, 0x001a, 0, "Environment", 0x0002, 1000, ctypes.byref(result))
        print("Open a new terminal to use pilot.")
        return
    shell = Path(os.environ.get("SHELL", "/bin/sh")).name
    home = Path.home()
    if shell == "fish":
        config = home / ".config/fish/conf.d/openpilot-path.fish"
        line = 'fish_add_path "$HOME/.local/bin"'
    elif shell == "zsh":
        config = Path(os.environ.get("ZDOTDIR", home)) / ".zshrc"
        line = 'export PATH="$HOME/.local/bin:$PATH"'
    else:
        config = home / ".bashrc" if shell == "bash" else home / ".profile"
        line = 'export PATH="$HOME/.local/bin:$PATH"'
    if str(folder) in os.environ.get("PATH", "").split(os.pathsep):
        return
    if config.is_symlink() or (config.exists() and not config.is_file()):
        print(f"PATH configuration left unchanged: {config}. Add {folder} to PATH.")
        return
    marker = "# openpilot: user executable directory"
    original = config.read_text(encoding="utf-8") if config.exists() else ""
    if marker not in original:
        config.parent.mkdir(parents=True, exist_ok=True)
        with config.open("a", encoding="utf-8") as file:
            file.write(f"\n{marker}\n{line}\n")
    print(f"PATH registered in {config}. Open a new terminal to use pilot.")


def register(root, profile):
    path, expected = check(root, profile)
    if path.parent.is_symlink():
        raise ValueError("Refusing a linked launcher directory.")
    path.parent.mkdir(parents=True, exist_ok=True)
    created = False
    try:
        if not path.exists():
            with path.open("xb") as file:
                created = True
                file.write(expected)
            path.chmod(0o755)
        path_registration()
    except BaseException:
        if created:
            path.unlink(missing_ok=True)
        raise
    print(f"Registered {path}")


def remove(root, profile):
    path = command_path()
    if not path.is_symlink() and path.is_file() and path.read_bytes() == content(root, profile):
        path.unlink()
        print(f"Removed {path}")
