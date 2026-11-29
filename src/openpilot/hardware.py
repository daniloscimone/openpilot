import json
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
    gpus = []
    flags = []
    pressure = None
    if system == "Darwin":
        total, available = mac_memory()
        cpu = command_text("/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string") or cpu
        cores = command_text("/usr/sbin/sysctl", "-n", "hw.physicalcpu")
        physical = int(cores) if cores.isdecimal() else None
        flags = command_text("/usr/sbin/sysctl", "-n", "machdep.cpu.features").split()
        display = command_text("/usr/sbin/system_profiler", "SPDisplaysDataType", "-json")
        if display:
            try:
                gpus = [
                    {"name": item.get("sppci_model"), "acceleration": "Metal" if item.get("spdisplays_metal") else None,
                     "dedicated_vram_bytes": None}
                    for item in json.loads(display).get("SPDisplaysDataType", [])
                ]
            except (ValueError, TypeError):
                pass
        pressure = command_text("/usr/bin/pmset", "-g", "therm")[:350] or None
    elif system == "Linux":
        try:
            mem = dict(re.findall(r"^(MemTotal|MemAvailable):\s+(\d+)", Path("/proc/meminfo").read_text(), re.M))
            total = int(mem["MemTotal"]) * 1024
            available = int(mem["MemAvailable"]) * 1024
            processor = Path("/proc/cpuinfo").read_text()
            if name := re.search(r"^model name\s*:\s*(.+)$", processor, re.M):
                cpu = name[1].strip()
            if features := re.search(r"^(?:flags|Features)\s*:\s*(.+)$", processor, re.M):
                flags = features[1].split()
            cores = re.findall(r"physical id\s*:\s*(\d+).*?core id\s*:\s*(\d+)", processor, re.S)
            physical = len(set(cores)) or None
        except (OSError, KeyError, ValueError):
            pass
    elif system == "Windows":
        powershell = shutil.which("powershell") or shutil.which("pwsh")
        if powershell:
            data = command_text(
                powershell, "-NoProfile", "-NonInteractive", "-Command",
                "$os=Get-CimInstance Win32_OperatingSystem; $cpus=@(Get-CimInstance Win32_Processor);"
                "@{total=$os.TotalVisibleMemorySize; free=$os.FreePhysicalMemory;"
                "cpu=$cpus[0].Name; cores=($cpus|Measure-Object NumberOfCores -Sum).Sum;"
                "gpus=@(Get-CimInstance Win32_VideoController|Select-Object -ExpandProperty Name)}"
                "|ConvertTo-Json -Compress",
            )
            try:
                report = json.loads(data)
                total, available = int(report["total"]) * 1024, int(report["free"]) * 1024
                cpu, physical = report["cpu"], int(report["cores"])
                gpus = [{"name": name, "acceleration": None, "dedicated_vram_bytes": None}
                        for name in report["gpus"]]
            except (ValueError, TypeError, KeyError):
                pass
    if system in {"Linux", "Windows"} and (nvidia := shutil.which("nvidia-smi")):
        query = command_text(nvidia, "--query-gpu=name,memory.total,memory.free,utilization.gpu",
                             "--format=csv,noheader,nounits")
        nvidia_gpus = []
        for line in query.splitlines():
            parts = line.rsplit(",", 3)
            if len(parts) == 4 and parts[1].strip().isdecimal():
                nvidia_gpus.append({"name": parts[0].strip(), "acceleration": "CUDA",
                                    "dedicated_vram_bytes": int(parts[1]) * 1024**2,
                                    "free_vram_bytes": int(parts[2]) * 1024**2 if parts[2].strip().isdecimal() else None,
                                    "utilization_percent": int(parts[3]) if parts[3].strip().isdecimal() else None})
        gpus = nvidia_gpus or gpus
    disk = shutil.disk_usage(Path.home())
    return {
        "system": system, "architecture": platform.machine(), "cpu": cpu,
        "physical_cores": physical, "logical_cores": os.cpu_count(),
        "ram_bytes": total, "available_ram_bytes": available,
        "disk_free_bytes": disk.free, "unified_memory": system == "Darwin" and platform.machine() == "arm64",
        "display_server": "Quartz" if system == "Darwin" else
        "Wayland" if os.environ.get("WAYLAND_DISPLAY") else "X11" if os.environ.get("DISPLAY") else None,
        "gpu_acceleration": next((item["acceleration"] for item in gpus if item["acceleration"]), None),
        "gpus": gpus, "instruction_sets": flags, "thermal_status": pressure,
        "load_average": os.getloadavg() if hasattr(os, "getloadavg") else None,
    }


def toolchains() -> dict:
    binaries = ("git", "docker", "podman", "npm", "bun", "pnpm", "yarn", "uv", "cargo", "make", "cmake",
                "gradle", "mvn", "gcc", "clang", "ollama", "llama-server", "lms", "bash", "zsh", "fish", "pwsh", "cmd")
    return {name: bool(shutil.which(name)) for name in binaries}


def resource_policy(profile: str, data: dict) -> dict:
    free = data["available_ram_bytes"]
    gib = 1024**3
    reserve = max(2 * gib, int((data.get("ram_bytes") or 0) * 0.15))
    budget = max(0, free - reserve) if free is not None else None
    low = budget is not None and budget < 2 * gib
    if profile == "auto":
        profile = ("potato" if low else "lite" if budget is not None and budget < 4 * gib else
                   "workstation" if budget and budget >= 25 * gib and data.get("gpu_acceleration") else
                   "performance" if budget and budget >= 12 * gib and data.get("gpu_acceleration") else "balanced")
    context = {"potato": 3072, "lite": 4096, "balanced": 8192, "performance": 16384,
               "workstation": 32768, "custom": 8192}[profile]
    if low:
        context = min(context, 4096)
    return {"profile": profile, "ollama_context": context,
            "keep_alive": "30s" if low or profile in {"potato", "lite"} else "5m",
            "max_local_parallel": 1, "available_ram_bytes": free,
            "reserved_ram_bytes": reserve, "inference_ram_budget_bytes": budget}
