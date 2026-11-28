import importlib.metadata
import os
import platform
import shutil
import subprocess
from pathlib import Path

from .desktop import mac_permissions


def doctor(tui: Path | None = None) -> dict:
    versions = {}
    for name in ("pydantic", "httpx", "keyring", "playwright", "PySide6-Essentials", "pyobjc-framework-Quartz"):
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    ram = None
    try:
        if platform.system() == "Darwin":
            ram = int(subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.memsize"],
                                             stderr=subprocess.DEVNULL, timeout=2))
        elif hasattr(os, "sysconf"):
            ram = int(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"))
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    browsers = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH",
                    Path.home() / ("Library/Caches/ms-playwright" if platform.system() == "Darwin" else ".cache/ms-playwright")))
    return {
        "system": platform.system(), "release": platform.mac_ver()[0] or platform.release(),
        "architecture": platform.machine(), "python": platform.python_version(), "ram_bytes": ram,
        "packages": versions, "bun": bool(shutil.which("bun")),
        "opentui": bool(tui and (tui.parent.parent / "node_modules/@opentui/core/package.json").exists()),
        "chromium": any(browsers.glob("chromium-*")) or any(browsers.glob("chromium_headless_shell-*")), "ollama_executable": bool(shutil.which("ollama")),
        "macos_permissions": mac_permissions(),
    }
