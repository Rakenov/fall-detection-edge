"""Utilidades de sistema: watchdog systemd (RF-12), temperatura (RNF-10) y RAM (RNF-04)."""
import os
import socket


def sd_notify(message: str) -> bool:
    """Notifica a systemd (READY=1 / WATCHDOG=1) sin dependencias externas."""
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return False
    if addr.startswith("@"):
        addr = "\0" + addr[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.connect(addr)
            sock.sendall(message.encode())
        return True
    except OSError:
        return False


def cpu_temp_c():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            return int(f.read().strip()) / 1000.0
    except (OSError, ValueError):
        return None


def rss_mb():
    try:
        with open("/proc/self/statm") as f:
            pages = int(f.read().split()[1])
        return pages * os.sysconf("SC_PAGE_SIZE") / (1024 * 1024)
    except (OSError, ValueError, IndexError):
        return None

def health_line(
    fps: float,
    temp_c: float | None,
    rss_mb: float | None,
    pending_alerts: int = 0,
) -> str:
    temp_part = f"{temp_c:.1f}C" if temp_c is not None else "None"
    rss_part = f"{rss_mb:.1f}MB" if rss_mb is not None else "None"
    return f"HEALTH fps={fps:.1f} temp={temp_part} rss={rss_part} pending={pending_alerts}"