"""Cuántas caídas de un dataset permiten confirmar la ALARMA a los 5 s (RF-06/RF-07).

Usa las etiquetas temporales de OmniFall (CSV con columnas path,label,start,end,subject,cam,dataset;
disponibles en Hugging Face: simplexsigil2/omnifall, carpeta labels/). Para cada segmento `fall`
mide cuánto tiempo la persona permanece en el suelo justo después (segmentos contiguos `fallen`
o `lying`). Una caída es APTA si ese tiempo >= ventana + margen.

  python tools/select_long_lie.py labels/up_fall.csv labels/le2i.csv labels/mcfd.csv
  python tools/select_long_lie.py labels/GMDCSA24.csv --window 5 --margin 1 --out aptas.csv

No descarga nada: sirve para decidir, antes de bajar los videos, si un dataset vale la pena.
"""
import argparse
import csv
import re
import statistics
import sys
from collections import defaultdict

NAMES = ["walk", "fall", "fallen", "sit_down", "sitting", "lie_down", "lying", "stand_up",
         "standing", "other", "kneel_down", "kneeling", "squat_down", "squatting", "crawl", "jump"]
FLOOR = {"fallen", "lying"}
GAP = 0.25          # tolerancia (s) entre segmentos contiguos


def norm_label(raw):
    raw = str(raw).strip()
    if raw.isdigit():
        return NAMES[int(raw)]
    return re.sub(r"^\d+", "", raw)          # "2fallen" -> "fallen"


def analyze(rows, window=5.0, margin=1.0):
    """rows: iterable de dicts con path,label,start,end[,cam,dataset]. Devuelve un dict por evento de caída."""
    videos = defaultdict(list)
    for r in rows:
        key = (r.get("dataset", ""), r["path"], r.get("cam", ""))
        videos[key].append((float(r["start"]), float(r["end"]), norm_label(r["label"])))
    events = []
    for (dataset, path, cam), segs in videos.items():
        segs.sort()
        video_end = max(e for _, e, _ in segs)
        for i, (fs, fe, lab) in enumerate(segs):
            if lab != "fall":
                continue
            t, floor = fe, 0.0
            for s, e, l in segs:
                if (s, e, l) == (fs, fe, lab) or e <= t or s < fs:
                    continue
                if s > t + GAP or l not in FLOOR:      # hueco o la persona dejó de estar en el suelo
                    break
                floor += e - max(s, t)
                t = e
            events.append({"dataset": dataset, "path": path, "cam": cam, "fall_start": fs,
                           "fall_end": fe, "floor_s": round(floor, 2),
                           "clip_after_fall_s": round(video_end - fe, 2),
                           "apta": floor >= window + margin})
    return events


def summarize(events, window, margin):
    by = defaultdict(list)
    for ev in events:
        by[ev["dataset"] or "?"].append(ev)
    print(f"Caída APTA = tiempo en el suelo tras la caída >= {window:g} s (ventana) + {margin:g} s (margen)\n")
    print(f"{'dataset':<12}{'caídas':>8}{'aptas':>8}{'% aptas':>9}{'mediana suelo (s)':>20}{'máx (s)':>9}")
    for ds, evs in sorted(by.items()):
        fl = [e["floor_s"] for e in evs]
        ok = sum(e["apta"] for e in evs)
        print(f"{ds:<12}{len(evs):>8}{ok:>8}{100 * ok / len(evs):>8.0f}%{statistics.median(fl):>20.1f}{max(fl):>9.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="+")
    ap.add_argument("--window", type=float, default=5.0)
    ap.add_argument("--margin", type=float, default=1.0)
    ap.add_argument("--out")
    args = ap.parse_args()
    rows = []
    for p in args.csv:
        with open(p, newline="", encoding="utf-8") as f:
            rows += list(csv.DictReader(f))
    events = analyze(rows, args.window, args.margin)
    if not events:
        sys.exit("No se encontraron segmentos 'fall' en los CSV indicados.")
    summarize(events, args.window, args.margin)
    if args.out:
        with open(args.out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(events[0]))
            w.writeheader()
            w.writerows(events)
        print(f"\nDetalle por evento en {args.out}")


if __name__ == "__main__":
    main()
