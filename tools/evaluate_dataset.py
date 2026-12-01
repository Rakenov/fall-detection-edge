"""Evalúa sensibilidad/especificidad y FPS sobre videos etiquetados (RNF-03, RNF-06, RNF-07).

Estructura esperada:   <raiz>/fall/*.mp4   (caídas)     <raiz>/adl/*.mp4   (actividades diarias)
Uso:  python tools/evaluate_dataset.py data/urfd --out resultados.csv

Usa el mismo DetectionPipeline que main.py. No envía alertas ni guarda video.
"""
import argparse
import csv
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.config import Settings                  # noqa: E402
from core.fsm_fall import SystemState             # noqa: E402
from core.pipeline import DetectionPipeline       # noqa: E402

VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv"}


def run_video(path, settings):
    from adapters.camera_in import CameraInputAdapter   # import tardío: requiere mediapipe
    cam = CameraInputAdapter(
        source=str(path),
        min_detection_confidence=settings.get("pose", "min_detection_confidence", 0.75),
        min_presence_confidence=settings.get("pose", "min_presence_confidence", 0.75),
        min_tracking_confidence=settings.get("pose", "min_tracking_confidence", 0.7),
        low_light_enhance=settings.get("pose", "low_light_enhance", True),
        low_light_threshold=settings.get("pose", "low_light_threshold", 70.0))
    pipe = DetectionPipeline.from_settings(settings)
    alarm, frames, state = False, 0, SystemState.NORMAL
    t0 = time.perf_counter()
    while True:
        res = cam.read()
        if not res.ok:
            break
        h, w = res.frame.shape[:2]
        r = pipe.process(res.landmarks, w, h, res.timestamp_s)
        alarm |= r.fsm.alarm
        state = r.fsm.state
        frames += 1
    elapsed = max(time.perf_counter() - t0, 1e-9)
    cam.release()
    return alarm, state, frames / elapsed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--config")
    ap.add_argument("--out", default="resultados_evaluacion.csv")
    ap.add_argument("--count-pending", action="store_true",
                    help="un video que termina en INMOVILIDAD (clip más corto que la ventana) cuenta como positivo")
    args = ap.parse_args()
    settings = Settings.load(args.config, required=False)

    rows, tp = [], 0
    counts = {"TP": 0, "FN": 0, "FP": 0, "TN": 0}
    for label in ("fall", "adl"):
        for path in sorted(p for p in (Path(args.root) / label).glob("*") if p.suffix.lower() in VIDEO_EXT):
            alarm, state, fps = run_video(path, settings)
            positive = alarm or (args.count_pending and state is SystemState.INMOVILIDAD)
            key = {("fall", True): "TP", ("fall", False): "FN",
                   ("adl", True): "FP", ("adl", False): "TN"}[(label, positive)]
            counts[key] += 1
            rows.append([path.name, label, int(positive), key, f"{fps:.2f}"])
            print(f"{path.name:40s} {label:5s} -> {key}  ({fps:.1f} FPS)")

    TP, FN, FP, TN = (counts[k] for k in ("TP", "FN", "FP", "TN"))
    div = lambda a, b: a / b if b else float("nan")
    sens, spec = div(TP, TP + FN), div(TN, TN + FP)
    prec = div(TP, TP + FP)
    f1 = div(2 * prec * sens, prec + sens) if prec == prec and sens == sens else float("nan")
    fps_list = [float(r[4]) for r in rows]
    print(f"\nTP={TP} FN={FN} FP={FP} TN={TN}")
    print(f"Sensibilidad={sens:.3f}  Especificidad={spec:.3f}  Precisión={prec:.3f}  F1={f1:.3f}")
    if fps_list:
        print(f"FPS mediana={statistics.median(fps_list):.1f}  mín={min(fps_list):.1f}")
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["video", "clase", "alarma", "resultado", "fps"], *rows])
    print(f"Detalle por video en {args.out} (útil para la prueba de Wilcoxon).")


if __name__ == "__main__":
    main()
