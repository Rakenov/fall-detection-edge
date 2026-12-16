"""Línea base GMM con la MISMA configuración FSM que el detector por pose."""
import csv, sys, time
from pathlib import Path
import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.config import Settings
from core.baseline_gmm import GmmFrontEnd
from core.fsm_fall import SystemState
from core.pipeline import DetectionPipeline

root = Path(sys.argv[1])
cfg_path = sys.argv[2]
out_path = sys.argv[3]
settings = Settings.load(cfg_path, required=False)

# Verificación: debe mostrar 2.0 / 0.35 / 50.0
probe = DetectionPipeline.from_settings(settings)
print("Configuración FSM efectiva:", probe.fsm.__dict__.get("config", probe.fsm.__dict__))

rows = []
for cls in ["fall", "adl"]:
    for vid in sorted((root / cls).glob("*.*")):
        if vid.suffix.lower() not in {".mp4", ".avi", ".mov", ".mkv"}:
            continue
        cap = cv2.VideoCapture(str(vid))
        fps_meta = cap.get(cv2.CAP_PROP_FPS)
        fps_meta = fps_meta if fps_meta and fps_meta > 1 else 30.0
        gmm = GmmFrontEnd()
        fsm = DetectionPipeline.from_settings(settings).fsm  # FSM nueva por video
        alarm, state, frames = False, SystemState.NORMAL, 0
        t0 = time.perf_counter()
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            t_s = frames / fps_meta
            feat = gmm.update(frame, t_s)
            out = fsm.process(feat, t_s)   # mismo trato que pose: None también entra a la FSM
            alarm |= out.alarm
            state = out.state
            frames += 1
        elapsed = max(time.perf_counter() - t0, 1e-9)
        cap.release()
        pred = alarm or state == SystemState.INMOVILIDAD
        res = ("TP" if pred else "FN") if cls == "fall" else ("FP" if pred else "TN")
        rows.append([vid.name, cls, int(alarm), res, round(frames / elapsed, 2)])

with open(out_path, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["video", "clase", "alarma", "resultado", "fps"])
    w.writerows(rows)
print(f"Listo: {len(rows)} videos en {out_path}")