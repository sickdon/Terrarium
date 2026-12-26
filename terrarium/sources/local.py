"""Read the host directly from /proc (Linux), with no exporter to install.

Inside a container, mount the host's /proc and / read-only and point TERRARIUM_PROC and
TERRARIUM_DISK_PATH at them (see docker-compose.example.yml).
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path


class Local:
    name = "local"

    def __init__(self, proc: str = "/proc", disk_path: str = "/", reboot_file: str = "/var/run/reboot-required",
                 apt_check: str = "/usr/lib/update-notifier/apt-check"):
        self.proc = Path(proc)
        self.disk_path = disk_path
        self.reboot_file = Path(reboot_file)
        self.apt_check = apt_check
        self._lock = threading.Lock()
        self._cpu_prev: tuple[float, float] | None = None
        self._net_prev: tuple[float, float] | None = None
        self._updates: tuple[float, dict | None] = (0.0, None)

    # ---------------------------------------------------------------- parsing (pure, tested)
    @staticmethod
    def parse_stat(text: str) -> tuple[float, float]:
        """(busy, total) jiffies from the first line of /proc/stat."""
        f = [float(x) for x in text.splitlines()[0].split()[1:]]
        idle = f[3] + (f[4] if len(f) > 4 else 0)
        total = sum(f[:8])
        return total - idle, total

    @staticmethod
    def parse_meminfo(text: str) -> dict[str, float]:
        out = {}
        for line in text.splitlines():
            k, _, v = line.partition(":")
            parts = v.split()
            if parts:
                out[k.strip()] = float(parts[0]) * (1024 if len(parts) > 1 and parts[1] == "kB" else 1)
        return out

    @staticmethod
    def parse_netdev(text: str) -> float:
        """Total bytes received + sent on every interface except loopback and virtual ones."""
        total = 0.0
        for line in text.splitlines()[2:]:
            name, _, rest = line.partition(":")
            name = name.strip()
            if name == "lo" or name.startswith(("veth", "docker", "br-", "virbr")):
                continue
            f = rest.split()
            if len(f) >= 9:
                total += float(f[0]) + float(f[8])
        return total

    # ---------------------------------------------------------------- reading
    def _read(self, name: str) -> str:
        return (self.proc / name).read_text()

    def _cpu(self) -> float | None:
        busy, total = self.parse_stat(self._read("stat"))
        prev = self._cpu_prev
        if prev is None:                         # first call: sample twice, a quarter of a second apart
            time.sleep(0.25)
            prev = (busy, total)
            busy, total = self.parse_stat(self._read("stat"))
        self._cpu_prev = (busy, total)
        dt = total - prev[1]
        return max(0.0, min(100.0, 100 * (busy - prev[0]) / dt)) if dt > 0 else None

    def _netdev(self) -> str:
        # /proc/net belongs to the reader's network namespace: with the host's /proc mounted in a container,
        # PID 1's view is the host's (if readable), otherwise we see the container's own traffic.
        if str(self.proc) != "/proc":
            try:
                return self._read("1/net/dev")
            except OSError:
                pass
        return self._read("net/dev")

    def _net(self) -> float | None:
        now, total = time.monotonic(), self.parse_netdev(self._netdev())
        prev, self._net_prev = self._net_prev, (now, total)
        if prev is None or now <= prev[0]:
            return None
        return max(0.0, (total - prev[1]) / (now - prev[0]))

    def host(self) -> dict | None:
        try:
            mem = self.parse_meminfo(self._read("meminfo"))
            cpu = self._cpu()
        except (OSError, ValueError, IndexError):
            return None
        tot, avail = mem.get("MemTotal", 0), mem.get("MemAvailable", mem.get("MemFree", 0))
        sw_tot, sw_free = mem.get("SwapTotal", 0), mem.get("SwapFree", 0)
        out = {"cpu": cpu, "ram": 100 * (1 - avail / tot) if tot else None, "ram_used": tot - avail, "ram_total": tot,
               "swap": 100 * (1 - sw_free / sw_tot) if sw_tot else None, "cores": os.cpu_count() or 1}
        try:
            st = os.statvfs(self.disk_path)
            size, free = st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize
            out.update(disk=100 * (1 - free / size) if size else None, disk_free=free, disk_total=size)
        except OSError:
            pass
        try:
            load = [float(x) for x in self._read("loadavg").split()[:3]]
            out.update(load1=load[0], load5=load[1], load15=load[2])
        except (OSError, ValueError):
            pass
        try:
            out["net_bps"] = self._net()
            out["uptime_s"] = float(self._read("uptime").split()[0])
        except (OSError, ValueError, IndexError):
            pass
        return out

    def updates(self) -> dict | None:
        """Debian/Ubuntu: apt-check (at most once an hour) and /var/run/reboot-required."""
        with self._lock:
            when, cached = self._updates
            if time.time() - when < 3600 and cached is not None:
                out = dict(cached)
            else:
                out = None
                if os.path.exists(self.apt_check):
                    try:
                        r = subprocess.run([self.apt_check], capture_output=True, text=True, timeout=120)
                        pending, security = (int(x) for x in r.stderr.strip().split(";")[:2])
                        out = {"pending": pending, "security": security}
                    except (OSError, ValueError, subprocess.SubprocessError):
                        out = None
                self._updates = (time.time(), out)
        if out is None and not self.reboot_file.exists():
            return None
        out = out or {"pending": 0, "security": 0}
        try:
            out["reboot_required"] = self.reboot_file.exists()
            out["reboot_since"] = self.reboot_file.stat().st_mtime if out["reboot_required"] else None
        except OSError:
            out["reboot_required"] = False
        return out
