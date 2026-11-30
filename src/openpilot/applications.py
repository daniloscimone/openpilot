"""Discover installed applications and dispatch explicitly requested OS operations."""

import asyncio
import configparser
import os
import platform
import plistlib
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .desktop import Desktop, mac_permissions, windows
from .privacy import safe_text


@dataclass(frozen=True)
class Application:
    id: str
    name: str
    path: Path
    version: str = ""
    url_handler: bool = False


async def launch_command(*argv: str) -> None:
    task = await asyncio.create_subprocess_exec(
        *argv, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(15):
            if await task.wait():
                raise RuntimeError(f"{Path(argv[0]).name} could not open the selected target.")
    finally:
        if task.returncode is None:
            task.kill()
            await task.wait()


class ApplicationAdapter:
    def discover(self) -> list[Application]:
        raise RuntimeError("Application discovery is unavailable on this platform.")

    def default_browser(self) -> str | None:
        return None

    def state(self, app: Application) -> dict:
        return {"running": None, "windows": [], "focused": None}

    def windows(self) -> list[dict]:
        return []

    async def launch(self, app: Application, url: str | None = None) -> None:
        raise RuntimeError("Application launch is unavailable on this platform.")

    def window_command(self, window: int, operation: str, bounds: tuple[int, ...] = ()) -> None:
        raise RuntimeError("Native window commands are unavailable on this platform.")

    def inspect(self, window: int) -> tuple:
        raise RuntimeError("Native accessibility inspection is unavailable on this platform.")

    def quit(self, app: Application, pid: int) -> None:
        raise RuntimeError("Native application termination is unavailable on this platform.")


class MacApplications(ApplicationAdapter):
    roots = (Path("/Applications"), Path("/System/Applications"), Path("/System/Library/CoreServices"))

    def discover(self) -> list[Application]:
        apps = {}
        for root in (*self.roots, Path.home() / "Applications"):
            for path in (*root.glob("*.app"), *root.glob("*/*.app")):
                try:
                    with (path / "Contents/Info.plist").open("rb") as file:
                        info = plistlib.load(file)
                except (OSError, ValueError, plistlib.InvalidFileException):
                    continue
                if not isinstance(info, dict):
                    continue
                ident = info.get("CFBundleIdentifier")
                if not isinstance(ident, str) or not ident:
                    continue
                document_types = info.get("CFBundleDocumentTypes", ())
                handles_html = isinstance(document_types, (list, tuple)) and any(
                    isinstance(item, dict) and "public.html" in (item.get("LSItemContentTypes") or ())
                    for item in document_types
                )
                apps.setdefault(ident, Application(
                    ident, safe_text(str(info.get("CFBundleDisplayName") or info.get("CFBundleName") or path.stem), 200),
                    path, safe_text(str(info.get("CFBundleShortVersionString") or ""), 100), handles_html,
                ))
        return list(apps.values())

    def default_browser(self) -> str | None:
        try:
            from AppKit import NSURL, NSBundle, NSWorkspace
        except ImportError:
            return None
        path = NSWorkspace.sharedWorkspace().URLForApplicationToOpenURL_(NSURL.URLWithString_("https://example.org"))
        bundle = NSBundle.bundleWithURL_(path) if path else None
        return str(bundle.bundleIdentifier()) if bundle and bundle.bundleIdentifier() else None

    def state(self, app: Application) -> dict:
        try:
            from AppKit import NSRunningApplication, NSWorkspace
        except ImportError:
            return super().state(app)
        instances = NSRunningApplication.runningApplicationsWithBundleIdentifier_(app.id)
        pids = {int(instance.processIdentifier()) for instance in instances
                if instance.bundleURL() and Path(str(instance.bundleURL().path())).resolve() == app.path.resolve()}
        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        return {"running": bool(pids), "pids": sorted(pids), "windows": [item for item in windows() if item["pid"] in pids],
                "focused": bool(front and int(front.processIdentifier()) in pids)}

    def windows(self) -> list[dict]:
        return windows()

    async def launch(self, app: Application, url: str | None = None) -> None:
        await launch_command("/usr/bin/open", "-a", str(app.path), *([url] if url else []))

    @staticmethod
    def window(window: int) -> dict:
        item = next((item for item in windows() if item["id"] == window), None)
        if item is None:
            raise LookupError("The selected window is unavailable.")
        if not mac_permissions()["accessibility"]:
            raise PermissionError("Grant Accessibility permission to the openpilot. launcher in macOS Settings.")
        return item

    def inspect(self, window: int) -> tuple:
        return Desktop(window, None).accessibility(self.window(window))

    def quit(self, app: Application, pid: int) -> None:
        from AppKit import NSRunningApplication

        instance = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        if (not instance or instance.bundleIdentifier() != app.id or not instance.bundleURL()
                or Path(str(instance.bundleURL().path())).resolve() != app.path.resolve()
                or pid in {os.getpid(), os.getppid()}):
            raise PermissionError("The selected application process changed.")
        if not instance.terminate():
            raise RuntimeError("macOS did not accept the quit request.")

    def window_command(self, window: int, operation: str, bounds: tuple[int, ...] = ()) -> None:
        import ApplicationServices as ax
        from AppKit import NSRunningApplication

        item = self.window(window)
        app = ax.AXUIElementCreateApplication(item["pid"])
        matches = [node for node in Desktop.ax_value(app, "AXWindows") or ()
                   if item["title"] and safe_text(Desktop.ax_value(node, "AXTitle") or "", 240) == item["title"]]
        if len(matches) != 1:
            raise LookupError("macOS did not identify one accessibility window for that selection.")
        node = matches[0]
        if operation == "focus":
            instance = NSRunningApplication.runningApplicationWithProcessIdentifier_(item["pid"])
            if not instance or not instance.activateWithOptions_(0) or ax.AXUIElementPerformAction(node, "AXRaise"):
                raise RuntimeError("macOS did not focus the selected window.")
        else:
            x, y, width, height = bounds
            for attribute, kind, value in (("AXPosition", ax.kAXValueCGPointType, (x, y)),
                                           ("AXSize", ax.kAXValueCGSizeType, (width, height))):
                if ax.AXUIElementSetAttributeValue(node, attribute, ax.AXValueCreate(kind, value)):
                    raise RuntimeError(f"macOS rejected {attribute} for the selected window.")


class LinuxApplications(ApplicationAdapter):
    def discover(self) -> list[Application]:
        user = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))
        system = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
        apps = {}
        seen = set()
        for directory in (user, *system):
            root = Path(directory) / "applications"
            if not root.is_absolute():
                continue
            for path in sorted(root.rglob("*.desktop")):
                ident = str(path.relative_to(root)).replace("/", "-")
                if ident in seen:
                    continue
                seen.add(ident)
                config = configparser.ConfigParser(interpolation=None, strict=False)
                try:
                    config.read(path, encoding="utf-8")
                    entry = config["Desktop Entry"]
                    if entry.get("Type") != "Application" or entry.getboolean("Hidden", fallback=False):
                        continue
                    apps[ident] = Application(ident, safe_text(entry["Name"], 200), path,
                                              url_handler="WebBrowser" in entry.get("Categories", "").split(";"))
                except (OSError, UnicodeError, ValueError, KeyError, configparser.Error):
                    continue
        return list(apps.values())

    def default_browser(self) -> str | None:
        if command := shutil.which("xdg-mime"):
            result = subprocess.run([command, "query", "default", "x-scheme-handler/https"],
                                    capture_output=True, text=True, timeout=3, check=False)
            return result.stdout.strip() or None
        return None

    async def launch(self, app: Application, url: str | None = None) -> None:
        command = shutil.which("gio")
        if not command:
            raise RuntimeError("Install or select a desktop with the GIO application launcher.")
        await launch_command(command, "launch", str(app.path), *([url] if url else []))

    @staticmethod
    def window_tool() -> str | None:
        return shutil.which("wmctrl") if os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY") else None

    def windows(self) -> list[dict]:
        if not (tool := self.window_tool()):
            return []
        output = subprocess.run([tool, "-lGpx"], text=True, capture_output=True, timeout=3, check=False)
        found = []
        for line in output.stdout.splitlines():
            parts = line.split(maxsplit=9)
            if len(parts) < 9:
                continue
            ident, _, pid, x, y, width, height, name, _, *title = parts
            try:
                found.append({"id": int(ident, 16), "pid": int(pid), "app": safe_text(name, 160),
                              "title": safe_text(title[0], 240) if title else "",
                              "bounds": dict(zip(("X", "Y", "Width", "Height"),
                                                 map(int, (x, y, width, height)), strict=True))})
            except ValueError:
                continue
        return found

    def state(self, app: Application) -> dict:
        term = normalize(app.path.stem)
        matches = [item for item in self.windows() if term in {normalize(part) for part in item["app"].split(".")}]
        return {"running": True if matches else None, "windows": matches, "focused": None}

    def window_command(self, window: int, operation: str, bounds: tuple[int, ...] = ()) -> None:
        if not (tool := self.window_tool()):
            raise RuntimeError("X11 window commands require wmctrl. The Wayland window adapter is unavailable.")
        argv = ("-a", hex(window)) if operation == "focus" else ("-r", hex(window), "-e", ",".join(map(str, (0, *bounds))))
        if subprocess.run([tool, "-i", *argv], timeout=3, check=False, capture_output=True).returncode:
            raise RuntimeError("The X11 window manager rejected the operation.")


class WindowsApplications(ApplicationAdapter):
    def discover(self) -> list[Application]:
        import winreg

        apps = {}
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                try:
                    with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths",
                                        access=winreg.KEY_READ | view) as root:
                        for index in range(winreg.QueryInfoKey(root)[0]):
                            ident = winreg.EnumKey(root, index)
                            try:
                                with winreg.OpenKey(root, ident) as entry:
                                    raw = winreg.QueryValue(entry, None)
                                    path = Path(os.path.expandvars(raw.strip('"')))
                                    if path.is_absolute() and path.suffix.casefold() == ".exe" and path.is_file():
                                        apps.setdefault(ident.casefold(), Application(ident, path.stem, path))
                            except OSError:
                                continue
                except OSError:
                    continue
        return list(apps.values())

    async def launch(self, app: Application, url: str | None = None) -> None:
        await asyncio.to_thread(os.startfile, str(app.path), "open", url or "")

    def default_browser(self) -> str | None:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice") as entry:
                handler = winreg.QueryValueEx(entry, "ProgId")[0]
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, handler + r"\shell\open\command") as entry:
                command = os.path.expandvars(winreg.QueryValue(entry, None))
        except OSError:
            return None
        match = re.match(r'^"([^"]+\.exe)"|^([^"\s]+\.exe)\s', command, re.I)
        if not match:
            return None
        path = Path(match[1] or match[2]).resolve()
        return next((app.id for app in self.discover() if app.path.resolve() == path), None)

    def windows(self) -> list[dict]:
        import ctypes as c
        from ctypes import wintypes as w

        user = c.WinDLL("user32", use_last_error=True)
        kernel = c.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        kernel.OpenProcess.restype = w.HANDLE
        kernel.CloseHandle.argtypes = [w.HANDLE]
        kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)]
        user.IsWindowVisible.argtypes = [w.HWND]
        user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
        user.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, c.c_int]
        user.GetWindowRect.argtypes = [w.HWND, c.POINTER(w.RECT)]
        found = []

        @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def append(hwnd, _):
            if not user.IsWindowVisible(hwnd):
                return True
            pid = w.DWORD()
            rect = w.RECT()
            title = c.create_unicode_buffer(241)
            if not user.GetWindowTextW(hwnd, title, len(title)) or not user.GetWindowRect(hwnd, c.byref(rect)):
                return True
            user.GetWindowThreadProcessId(hwnd, c.byref(pid))
            handle = kernel.OpenProcess(0x1000, False, pid.value)
            if not handle:
                return True
            try:
                path = c.create_unicode_buffer(32768)
                size = w.DWORD(len(path))
                if kernel.QueryFullProcessImageNameW(handle, 0, path, c.byref(size)):
                    found.append({"id": int(hwnd), "pid": pid.value, "app": Path(path.value).stem,
                                  "title": safe_text(title.value, 240), "path": path.value,
                                  "bounds": {"X": rect.left, "Y": rect.top, "Width": rect.right - rect.left,
                                             "Height": rect.bottom - rect.top}})
            finally:
                kernel.CloseHandle(handle)
            return True

        user.EnumWindows(append, 0)
        return found

    def state(self, app: Application) -> dict:
        matches = [item for item in self.windows() if Path(item["path"]).resolve() == app.path.resolve()]
        return {"running": True if matches else None, "windows": matches, "focused": None}

    def window_command(self, window: int, operation: str, bounds: tuple[int, ...] = ()) -> None:
        import ctypes as c
        from ctypes import wintypes as w

        user = c.WinDLL("user32", use_last_error=True)
        user.SetForegroundWindow.argtypes = [w.HWND]
        user.SetWindowPos.argtypes = [w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT]
        applied = (user.SetForegroundWindow(window) if operation == "focus"
                   else user.SetWindowPos(window, 0, *bounds, 0x0004 | 0x0010))
        if not applied:
            raise RuntimeError("Windows did not apply the requested window operation.")


def normalize(name: str) -> str:
    return "".join(character for character in name.casefold() if character.isalnum())


class ApplicationManager:
    def __init__(self, adapter: ApplicationAdapter | None = None):
        adapters = {"Darwin": MacApplications, "Windows": WindowsApplications, "Linux": LinuxApplications}
        self.adapter = adapter if adapter is not None else adapters.get(platform.system(), ApplicationAdapter)()

    async def discover(self) -> list[Application]:
        return await asyncio.to_thread(self.adapter.discover)

    @staticmethod
    def match(query: str, apps: list[Application]) -> Application | None:
        term = normalize(query)
        picks = [app for app in apps if term and term in {normalize(app.id), normalize(app.name),
                                                         normalize(app.path.stem)}]
        if len(picks) > 1:
            raise LookupError("Several installed applications match. Use an application ID from /apps.")
        return picks[0] if picks else None

    async def open(self, app: Application, url: str | None = None) -> dict:
        if url is not None:
            from .destinations import explicit_url

            if explicit_url(url) != url:
                raise ValueError("Enter an HTTP or HTTPS address.")
        await self.adapter.launch(app, url)
        for _ in range(30):
            state = await self.state(app)
            if state["running"] is not False:
                return state
            await asyncio.sleep(0.15)
        raise RuntimeError(f"{app.name} did not appear in the running applications list.")

    async def state(self, app: Application) -> dict:
        return await asyncio.to_thread(self.adapter.state, app)

    async def open_recent_pdf(self) -> str:
        def find() -> Path:
            files = []
            for path in (Path.home() / "Downloads").iterdir():
                if path.suffix.casefold() != ".pdf" or path.is_symlink() or not path.is_file():
                    continue
                try:
                    files.append((path.stat().st_mtime_ns, path))
                except FileNotFoundError:
                    continue
            files.sort(reverse=True)
            if not files or len(files) > 1 and files[0][0] == files[1][0]:
                raise LookupError("Choose a PDF by its file name. Downloads has no uniquely newest PDF.")
            return files[0][1]

        path = await asyncio.to_thread(find)
        if isinstance(self.adapter, MacApplications):
            await launch_command("/usr/bin/open", str(path))
        elif isinstance(self.adapter, WindowsApplications):
            await asyncio.to_thread(os.startfile, str(path))
        elif isinstance(self.adapter, LinuxApplications) and (command := shutil.which("xdg-open")):
            await launch_command(command, str(path))
        else:
            raise RuntimeError("The platform could not open a PDF with its default viewer.")
        return safe_text(path.name, 240)


OPEN_REQUEST = re.compile(r"^(?:apri|avvia|lancia|open|launch|start)\s+(?:il |lo |la |l['’])?(.+)$", re.I)
OPEN_SITE = re.compile(r"\s+(?:e\s+(?:visita|apri|vai su)|and\s+(?:visit|open|go to))\s+", re.I)
RECENT_PDF = re.compile(r"^(?:pdf (?:che ho appena scaricato|appena scaricato)|(?:latest|last) downloaded pdf)$", re.I)


def application_request(objective: str) -> tuple[str, str | None] | None:
    if match := OPEN_REQUEST.fullmatch(objective.strip().rstrip(".")):
        name, *site = OPEN_SITE.split(match[1], maxsplit=1)
        return name.strip(' "“”'), site[0].strip() if site else None
    return None
