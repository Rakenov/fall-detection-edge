"""Auditoría de privacidad: Cero-Disco (RNF-01) y aislamiento de video (RNF-02).

  1) python tools/audit_privacy.py start                 # marca el instante inicial
  2) ... ejecutar main.py durante el período de prueba ...
  3) python tools/audit_privacy.py check [--pid PID]     # busca imágenes/video nuevos y revisa conexiones

check busca archivos de imagen o video creados o modificados desde `start` en: el proyecto,
el directorio personal, /tmp y /var/tmp (use --roots para cambiarlo) y lista las conexiones
de red del proceso main.py, avisando de cualquier destino distinto del broker MQTT y de la
API de Telegram. Es una evidencia de apoyo, no una prueba formal: revise los hallazgos.
"""
import argparse
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.config import PROJECT_ROOT, Settings   # noqa: E402

MARKER = Path(tempfile.gettempdir()) / "fall_detector_audit.marker"
MEDIA_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp", ".tif", ".tiff",
             ".mp4", ".avi", ".mov", ".mkv", ".webm", ".h264", ".mjpeg"}
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "site-packages", "__pycache__", ".cache",
             "proc", "sys", "dev", "run", "snap"}


def find_new_media(since: float, roots, extra_skip=()):
    skip = SKIP_DIRS | set(extra_skip)
    hits = []
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
            dirnames[:] = [d for d in dirnames if d not in skip]
            for name in filenames:
                if Path(name).suffix.lower() in MEDIA_EXT:
                    p = os.path.join(dirpath, name)
                    try:
                        if os.stat(p).st_mtime >= since:
                            hits.append(p)
                    except OSError:
                        pass
    return sorted(set(hits))


def find_pid():
    me = os.getpid()
    for d in Path("/proc").glob("[0-9]*"):
        try:
            cmd = (d / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        if int(d.name) != me and "main.py" in cmd and "python" in cmd:
            return int(d.name)
    return None


def connections(pid):
    """Conexiones TCP/UDP del proceso, usando `ss`. Devuelve lista de (estado, local, remoto)."""
    try:
        out = subprocess.run(["ss", "-H", "-tunp"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    res = []
    for ln in out.splitlines():
        if f"pid={pid}," in ln:
            parts = ln.split()
            if len(parts) >= 6:
                res.append((parts[1], parts[4], parts[5]))
    return res


def resolve(host):
    try:
        return {ai[4][0] for ai in socket.getaddrinfo(host, None)}
    except OSError:
        return set()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["start", "check"])
    ap.add_argument("--pid", type=int)
    ap.add_argument("--roots", nargs="*")
    ap.add_argument("--config")
    args = ap.parse_args()

    if args.action == "start":
        MARKER.write_text(str(time.time()))
        print(f"Marca de inicio guardada ({MARKER}). Ejecute ahora el sistema y luego: check")
        return

    if not MARKER.exists():
        sys.exit("Falta la marca inicial: ejecute primero `audit_privacy.py start`.")
    since = float(MARKER.read_text())
    roots = args.roots or [str(PROJECT_ROOT), str(Path.home()), "/tmp", "/var/tmp"]
    print(f"== RNF-01 Cero-Disco: archivos de imagen/video nuevos desde la marca (raíces: {', '.join(roots)})")
    hits = find_new_media(since, [r for r in roots if os.path.isdir(r)])
    if hits:
        print(f"HALLAZGOS ({len(hits)}): revise si los genera el sistema u otro programa")
        for h in hits[:50]:
            print("  ", h)
    else:
        print("0 archivos de imagen o video nuevos -> sin evidencia de persistencia de video")

    print("\n== RNF-02 Aislamiento: conexiones de red del proceso")
    pid = args.pid or find_pid()
    if pid is None:
        print("No se encontró un proceso main.py en ejecución (use --pid).")
        return
    conns = connections(pid)
    if conns is None:
        print("No se pudo ejecutar `ss` (solo Linux). Use: ss -tupn | grep python")
        return
    s = Settings.load(args.config, required=False)
    allowed_hosts = {s.get("mqtt", "broker", "localhost"), "api.telegram.org", "localhost", "127.0.0.1"}
    allowed_ips = set().union(*(resolve(h) for h in allowed_hosts)) | {"127.0.0.1", "::1"}
    if not conns:
        print(f"PID {pid}: sin conexiones abiertas en este instante (normal si no hay alertas en curso).")
    for state, local, remote in conns:
        ip = re.sub(r":\d+$", "", remote).strip("[]")
        flag = "ok" if ip in allowed_ips else "REVISAR"
        print(f"  {state:<10} {local:<24} -> {remote:<28} [{flag}]")
    print("Destinos permitidos: broker MQTT configurado y api.telegram.org")


if __name__ == "__main__":
    main()
