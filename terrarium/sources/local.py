"""Read the host directly from /proc (Linux), with no exporter to install.

Inside a container, mount the host's /proc read-only and point TERRARIUM_PROC at it (see
docker-compose.example.yml). Updates and the reboot flag come from, in this order:

- apt-check, when Terrarium runs on the host itself (Debian/Ubuntu);
- Ubuntu's summary in /var/lib/update-notifier/updates-available (the text of the login banner),
  which a container can read from a read-only mount of that folder;
- /var/run/reboot-required on the host, and in any case a newer kernel in /boot than the running one:
  a container cannot see /run safely (the Docker socket is there), but it can see /boot read-only.
"""
from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from pathlib import Path


class Local:
    name = "local"

    def __init__(self, proc: str = "/proc", disk_path: str = "/", reboot_file: str = "/var/run/reboot-required",
                 apt_check: str = "/usr/lib/update-notifier/apt-check",
                 updates_file: str = "/var/lib/update-notifier/updates-available", boot_dir: str = "/boot"):
        self.proc = Path(proc)
        self.disk_path = disk_path
        self.reboot_file = Path(reboot_file)
        self.apt_check = apt_check
        self.updates_file = Path(updates_file)
        self.boot_dir = Path(boot_dir)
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
        """Pending updates and the reboot flag. None when neither is known."""
        out = self._apt_check() or self._updates_file()
        since, waiting, flagged = [], [], False
        try:
            if self.reboot_file.exists():
                flagged = True
                since.append(self.reboot_file.stat().st_mtime)
                pkgs = self.reboot_file.with_name(self.reboot_file.name + ".pkgs")
                waiting = sorted({x.strip() for x in pkgs.read_text().split()} - {"linux-base"}) if pkgs.exists() else []
        except OSError:
            pass
        kernel = self._kernel()
        reasons = []
        if kernel:
            new, installed_at = kernel
            since.append(installed_at)
            reasons.append(f"kernel {new} is installed, {self._running_kernel()} is running")
            waiting = [n for n in waiting if not n.startswith("linux-image")]
        elif any(n.startswith("linux-image") for n in waiting):
            waiting = ["a new kernel"] + [n for n in waiting if not n.startswith("linux-image")]
        if waiting:
            reasons.append(("also waiting: " if kernel else "waiting: ") + ", ".join(waiting))
        elif flagged and not kernel:
            reasons.append("the system asks for it")
        if out is None and not reasons:
            return None
        out = dict(out or {"pending": 0, "security": 0})
        out["reboot_required"] = bool(reasons)
        out["reboot_since"] = min(since) if since else None
        out["reboot_reason"] = "; ".join(reasons) or None
        return out

    def _apt_check(self) -> dict | None:
        """apt-check on the host, at most once an hour (it takes a few seconds)."""
        with self._lock:
            when, cached = self._updates
            if time.time() - when < 3600:
                return dict(cached) if cached else None
            out = None
            if os.path.exists(self.apt_check):
                try:
                    r = subprocess.run([self.apt_check], capture_output=True, text=True, timeout=120)
                    pending, security = (int(x) for x in r.stderr.strip().split(";")[:2])
                    out = {"pending": pending, "security": security}
                except (OSError, ValueError, subprocess.SubprocessError):
                    out = None
            self._updates = (time.time(), out)
            return dict(out) if out else None

    def _updates_file(self) -> dict | None:
        try:
            return self.parse_updates_available(self.updates_file.read_text(errors="replace"))
        except OSError:
            return None

    @staticmethod
    def parse_updates_available(text: str) -> dict | None:
        """Counts from Ubuntu's login-banner summary, in English.

        Returns None when the text has numbers we cannot read (another language): better nothing
        than a wrong number. No numbers at all means no pending updates.
        """
        t = " ".join(text.split())
        t = re.sub(r"\d+ additional security updates? can be applied with ESM \w+\.?", "", t)  # needs Ubuntu Pro
        m = re.search(r"(\d+) (?:updates?|packages?) can be (?:applied immediately|updated)", t)
        if m:
            s = (re.search(r"(\d+) of these updates (?:is|are) (?:an? )?(?:standard )?security updates?", t)
                 or re.search(r"(\d+) updates? (?:is|are) (?:an? )?security updates?", t))
            return {"pending": int(m.group(1)), "security": int(s.group(1)) if s else 0}
        return None if re.search(r"\d", t) else {"pending": 0, "security": 0}

    def _running_kernel(self) -> str:
        try:
            return (self.proc / "sys" / "kernel" / "osrelease").read_text().strip()
        except OSError:
            return os.uname().release

    def _kernel(self) -> tuple[str, float] | None:
        """(newest kernel, when it was installed) if /boot has a newer kernel than the running one."""
        try:
            names = [n for n in os.listdir(self.boot_dir) if n.startswith("vmlinuz-")]
        except OSError:
            return None
        new = self.newer_kernel(self._running_kernel(), [n[len("vmlinuz-"):] for n in names])
        if not new:
            return None
        try:
            return new, (self.boot_dir / f"vmlinuz-{new}").stat().st_ctime
        except OSError:
            return None

    @staticmethod
    def newer_kernel(running: str, installed: list[str]) -> str | None:
        """The newest installed kernel if it is newer than the running one.

        Only when the running kernel is itself in the list: otherwise /boot belongs to something else
        (a VM with an external kernel, WSL, Docker Desktop) and we cannot tell.
        """
        def key(v: str):
            return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.split(r"(\d+)", v) if x]
        vers = [v for v in installed if v[:1].isdigit() and "rescue" not in v]
        if running not in vers:
            return None
        newest = max(vers, key=key)
        return newest if key(newest) > key(running) else None
