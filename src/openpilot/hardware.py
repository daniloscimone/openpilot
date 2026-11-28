import os
import platform
import re
import shutil
import subprocess
from pathlib import Path


def command_text(*argv: str) -> str:
    try:
        return subprocess.check_output(argv, text=True, stderr=subprocess.DEVNULL, timeout=2).strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def mac_memory() -> tuple[int | None, int | None]:
    total = command_text("/usr/sbin/sysctl", "-n", "hw.memsize")
    stats = command_text("/usr/bin/vm_stat")
    match = re.search(r"page size of (\d+) bytes", stats)
    available = None
    if match:
        pages = sum(int(value) for value in re.findall(r"Pages (?:free|speculative|inactive):\s+(\d+)", stats))
        available = int(match[1]) * pages if pages else None
    return int(total) if total.isdecimal() else None, available


def hardware() -> dict:
    system = platform.system()
    cpu = platform.processor() or platform.machine()
    physical = None
    total = available = None
    if system == "Darwin":
        total, available = mac_memory()
        cpu = command_text("/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string") or cpu
        cores = command_text("/usr/sbin/sysctl", "-n", "hw.physicalcpu")
        physical = int(cores) if cores.isdecimal() else None
    elif system == "Linux":
        try:
            mem = dict(re.findall(r"^(MemTotal|MemAvailable):\s+(\d+)", Path("/proc/meminfo").read_text(), re.M))
            total = int(mem["MemTotal"]) * 1024
            available = int(mem["MemAvailable"]) * 1024
        except (OSError, KeyError, ValueError):
            pass
    disk = shutil.disk_usage(Path.home())
    return {
        "system": system, "architecture": platform.machine(), "cpu": cpu,
        "physical_cores": physical, "logical_cores": os.cpu_count(),
        "ram_bytes": total, "available_ram_bytes": available,
        "disk_free_bytes": disk.free, "unified_memory": system == "Darwin" and platform.machine() == "arm64",
        "display_server": "Quartz" if system == "Darwin" else
        "Wayland" if os.environ.get("WAYLAND_DISPLAY") else "X11" if os.environ.get("DISPLAY") else None,
        "gpu_acceleration": None,
    }


def toolchains() -> dict:
    binaries = ("git", "docker", "podman", "npm", "bun", "pnpm", "yarn", "uv", "cargo", "make", "cmake",
                "gradle", "mvn", "gcc", "clang", "ollama", "llama-server", "lms", "bash", "zsh", "fish", "pwsh", "cmd")
    return {name: bool(shutil.which(name)) for name in binaries}


def resource_policy(profile: str, data: dict) -> dict:
    free = data["available_ram_bytes"]
    low = free is not None and free < 3 * 1024**3
    if profile == "auto":
        profile = "potato" if low else "balanced"
    context = {"potato": 3072, "lite": 4096, "balanced": 8192, "performance": 16384,
               "workstation": 32768, "custom": 8192}[profile]
    if low:
        context = min(context, 4096)
    return {"profile": profile, "ollama_context": context, "keep_alive": 0 if low or profile in {"potato", "lite"} else "5m",
            "max_local_parallel": 1, "available_ram_bytes": free}
