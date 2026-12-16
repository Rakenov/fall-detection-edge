"""Resume la bitácora (RNF-03, RNF-04, RNF-05, RNF-10) a partir de logs/fall_detector.log*.

  python tools/analyze_log.py [ruta_log] [--latex]

Lee las líneas "Entregado por telegram ... e2e=" y "Salud: ..." (o "HEALTH ...")
escritas por el sistema. La latencia se evalúa solo con entregas al primer intento
(sin reintentos), porque una entrega tras una caída de red mide la indisponibilidad
del enlace y no el funcionamiento normal.
"""
import argparse
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.config import PROJECT_ROOT   # noqa: E402

DELIVERY = re.compile(
    r"Entregado por (?P<ch>\w+): (?P<ev>\w+) \| e2e=(?P<e2e>[\d.]+)s\s*"
    r"(?:reintentos=(?P<retry>\d+)\s*)?\((?P<parts>[^)]*)\)"
)
PARTS = re.compile(r"t_(\w+)=([\d.]+)s")
HEALTH = re.compile(
    r"(?:Salud:|HEALTH)\s+fps=(?P<fps>[\d.]+)\s+temp=(?P<temp>\S+)\s+"
    r"rss=(?P<rss>\S+)\s+(?:pendientes|pending)=(?P<pend>\d+)"
)
ALARM = re.compile(r"FSM \w+ -> ALARMA")

LAT_TARGET, FPS_TARGET, RAM_TARGET, TEMP_TARGET = 3.0, 10.0, 500.0, 75.0


def read_lines(path: Path):
    files = sorted(path.parent.glob(path.name + "*"))
    if not files:
        sys.exit(f"No se encontró bitácora en {path}")
    for f in files:
        yield from f.read_text(encoding="utf-8", errors="replace").splitlines()


def parse(lines):
    r = {
        "lat": [],
        "lat_retry": 0,
        "parts": {"proc": [], "mqtt": [], "telegram": []},
        "fps": [],
        "rss": [],
        "temp": [],
        "alarms": 0,
    }
    for ln in lines:
        if ALARM.search(ln):
            r["alarms"] += 1
        m = DELIVERY.search(ln)
        if m and m["ch"] == "telegram" and m["ev"] == "FALL_DETECTED":
            retries = int(m["retry"]) if m["retry"] is not None else 0
            if retries > 0:
                r["lat_retry"] += 1
            else:
                r["lat"].append(float(m["e2e"]))
                for k, v in PARTS.findall(m["parts"]):
                    if k in r["parts"]:
                        r["parts"][k].append(float(v))
        m = HEALTH.search(ln)
        if m:
            r["fps"].append(float(m["fps"]))
            rss_str = m["rss"]
            if rss_str.endswith("MB"):
                r["rss"].append(float(rss_str[:-2]))
            temp_str = m["temp"]
            for suffix in ("°C", "C"):
                if temp_str.endswith(suffix):
                    r["temp"].append(float(temp_str[: -len(suffix)]))
                    break
    return r


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log", nargs="?", default=str(PROJECT_ROOT / "logs" / "fall_detector.log"))
    ap.add_argument("--latex", action="store_true")
    args = ap.parse_args()
    r = parse(read_lines(Path(args.log)))
    rows = []   # (indicador, objetivo, medición, estado)

    print(f"Alarmas (transiciones a ALARMA): {r['alarms']}")
    lat = r["lat"]
    if lat:
        ok = max(lat) <= LAT_TARGET
        print(
            f"\nLatencia e2e alerta Telegram (n={len(lat)}, solo primer intento; "
            f"{r['lat_retry']} entregas con reintentos excluidas)"
        )
        print(
            f"  media={statistics.mean(lat):.2f}s mediana={statistics.median(lat):.2f}s "
            f"p95={pct(lat, .95):.2f}s máx={max(lat):.2f}s  "
            f"<=3,0 s: {100 * sum(x <= LAT_TARGET for x in lat) / len(lat):.0f}%"
        )
        for k, label in (("proc", "t_proc_local"), ("mqtt", "t_mqtt"), ("telegram", "t_api_telegram")):
            v = r["parts"][k]
            if v:
                print(f"  {label:<15} media={statistics.mean(v):.3f}s máx={max(v):.3f}s")
        if len(lat) < 10:
            print("  AVISO: menos de 10 entregas; la cifra es poco representativa.")
        rows.append((
            "Latencia de alerta (RNF-05)",
            r"$\le 3{,}0\text{ s}$",
            f"máx. {max(lat):.2f} s; mediana {statistics.median(lat):.2f} s (n={len(lat)})",
            "Cumple" if ok else "No cumple",
        ))
    else:
        print("\nLatencia: no hay entregas FALL_DETECTED por Telegram al primer intento en la bitácora.")

    if r["fps"]:
        med = statistics.median(r["fps"])
        print(
            f"\nFPS en vivo (líneas de salud, n={len(r['fps'])}): mediana={med:.1f} mín={min(r['fps']):.1f} "
            f"(limitado por la cámara; la capacidad máxima se mide con evaluate_dataset.py)"
        )
        rows.append((
            "Velocidad en vivo (RNF-03)",
            r"$\ge 10\text{ FPS}$",
            f"mediana {med:.1f}; mín. {min(r['fps']):.1f}",
            "Cumple" if min(r["fps"]) >= FPS_TARGET else "No cumple",
        ))
    if r["rss"]:
        print(f"RAM residente: máx={max(r['rss']):.0f} MB (objetivo <= {RAM_TARGET:.0f} MB)")
        rows.append((
            "Memoria RAM (RNF-04)",
            r"$\le 500\text{ MB}$",
            f"máx. {max(r['rss']):.0f} MB",
            "Cumple" if max(r["rss"]) <= RAM_TARGET else "No cumple",
        ))
    else:
        print("RAM: sin datos (el sistema debe correr en Linux para leer /proc).")
    if r["temp"]:
        print(f"Temperatura CPU: máx={max(r['temp']):.0f} °C (objetivo <= {TEMP_TARGET:.0f} °C)")
        rows.append((
            "Temperatura (RNF-10)",
            r"$\le 75\,^\circ\text{C}$",
            f"máx. {max(r['temp']):.0f} °C",
            "Cumple" if max(r["temp"]) <= TEMP_TARGET else "No cumple",
        ))
    else:
        print("Temperatura: sin datos (solo disponible en equipos que exponen /sys/class/thermal, p.ej. Raspberry Pi).")

    if args.latex and rows:
        print("\n% --- filas LaTeX para la tabla de criterios ---")
        for ind, obj, med, est in rows:
            print(f"{ind} & {obj} & {med} & {est} \\\\")


if __name__ == "__main__":
    main()