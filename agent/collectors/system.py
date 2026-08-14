"""Cross-platform system metric collection built on psutil."""

from __future__ import annotations

import os
import platform
import socket
import time
from dataclasses import asdict, dataclass

import psutil


@dataclass
class SystemSnapshot:
    """Normalised view of a machine, identical on Windows and Linux."""

    hostname: str
    os: str
    cpu_percent: float
    memory_percent: float
    disk_percent: float
    memory_total_mb: float
    disk_total_gb: float
    uptime_seconds: int
    load_average: float | None = None
    network_sent_mb: float | None = None
    network_recv_mb: float | None = None
    ip_address: str | None = None

    def as_dict(self) -> dict:
        return asdict(self)


def describe_os() -> str:
    """Human readable operating system name, normalised across platforms."""
    system = platform.system()
    if system == "Linux":
        try:  # pragma: no cover - depends on the host distribution
            release = platform.freedesktop_os_release()
            name = release.get("PRETTY_NAME") or release.get("NAME", "Linux")
            return str(name)
        except (OSError, AttributeError):  # pragma: no cover
            return f"Linux {platform.release()}"
    if system == "Windows":
        edition = platform.win32_edition() if hasattr(platform, "win32_edition") else ""
        release = platform.release()
        return f"Windows {release} {edition}".strip()
    if system == "Darwin":  # pragma: no cover - not a target platform
        return f"macOS {platform.mac_ver()[0]}"
    return f"{system} {platform.release()}".strip()


def primary_ip_address() -> str | None:
    """Best-effort primary IPv4 address (no packets are actually sent)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.0.2.1", 53))  # TEST-NET-1, never routed
        return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:  # pragma: no cover - hostname not resolvable
            return None
    finally:
        sock.close()


def default_disk_path() -> str:
    """The mount point whose usage is reported as ``disk_percent``."""
    return "C:\\" if platform.system() == "Windows" else "/"


def uptime_seconds() -> int:
    return int(max(time.time() - psutil.boot_time(), 0))


def load_average() -> float | None:
    """1-minute load average, or ``None`` where the platform has none."""
    getloadavg = getattr(os, "getloadavg", None)
    if getloadavg is None:
        return None
    try:
        return round(getloadavg()[0], 2)
    except OSError:  # pragma: no cover
        return None


def collect(disk_path: str | None = None, cpu_interval: float = 0.3) -> SystemSnapshot:
    """Take one snapshot of the local machine."""
    path = disk_path or default_disk_path()
    memory = psutil.virtual_memory()
    try:
        disk = psutil.disk_usage(path)
    except OSError:
        disk = psutil.disk_usage(default_disk_path())

    net = psutil.net_io_counters()
    return SystemSnapshot(
        hostname=socket.gethostname(),
        os=describe_os(),
        cpu_percent=round(float(psutil.cpu_percent(interval=cpu_interval)), 2),
        memory_percent=round(float(memory.percent), 2),
        disk_percent=round(float(disk.percent), 2),
        memory_total_mb=round(memory.total / (1024**2), 2),
        disk_total_gb=round(disk.total / (1024**3), 2),
        uptime_seconds=uptime_seconds(),
        load_average=load_average(),
        network_sent_mb=round(net.bytes_sent / (1024**2), 2) if net else None,
        network_recv_mb=round(net.bytes_recv / (1024**2), 2) if net else None,
        ip_address=primary_ip_address(),
    )


def disk_usage_report() -> list[dict[str, float | str]]:
    """Usage of every mounted partition, used by the ``check_disk_space`` task."""
    report: list[dict[str, float | str]] = []
    for partition in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(partition.mountpoint)
        except (OSError, PermissionError):  # pragma: no cover - CD drives, etc.
            continue
        report.append(
            {
                "mountpoint": partition.mountpoint,
                "filesystem": partition.fstype,
                "total_gb": round(usage.total / (1024**3), 2),
                "used_gb": round(usage.used / (1024**3), 2),
                "free_gb": round(usage.free / (1024**3), 2),
                "percent": round(usage.percent, 2),
            }
        )
    return report
