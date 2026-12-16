import csv
import logging
import os
import random
import time

import cv2
import numpy as np

from tools import analyze_log, audit_privacy, compare_methods as cm
from tools.evaluate_dataset import RUNNERS, confusion_metrics


# ------------------------------------------------------------- Wilcoxon
def test_wilcoxon_exact_hand_computed():
    _, p2, how = cm.wilcoxon_signed_rank([1, 2, 3, 4, 5], "two-sided")
    assert how == "exacta" and abs(p2 - 2 / 32) < 1e-12
    _, pg, _ = cm.wilcoxon_signed_rank([1, 2, 3, 4, 5], "greater")
    assert abs(pg - 1 / 32) < 1e-12
    _, pl, _ = cm.wilcoxon_signed_rank([1, 2, 3, 4, 5], "less")
    assert pl == 1.0


def test_wilcoxon_matches_scipy():
    try:
        from scipy import stats
    except ImportError:
        return
    rnd = random.Random(1)
    for n in (6, 12, 25, 40):
        d = [rnd.gauss(0.3, 1.0) for _ in range(n)]
        for alt in ("two-sided", "greater", "less"):
            _, p, how = cm.wilcoxon_signed_rank(d, alt)
            assert how == "exacta"
            assert abs(p - stats.wilcoxon(d, alternative=alt).pvalue) < 1e-9, (n, alt)
    d = [1, 1, 2, 2, 3, -1, 4, 5, 5, -2, 6, 0, 7, 8]            # con empates y un cero
    for alt in ("two-sided", "greater"):
        _, p, how = cm.wilcoxon_signed_rank(d, alt)
        ref = stats.wilcoxon(d, alternative=alt, method="approx", correction=False).pvalue
        assert how == "aproximación normal" and abs(p - ref) < 1e-9


# ------------------------------------------------------------- comparación
def write_csv(path, rows, method):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["video", "clase", "alarma", "resultado", "fps", "metodo"])
        for r in rows:
            w.writerow([*r, method])


def test_compare_methods_end_to_end(tmp_path):
    import io, contextlib, sys
    rows_p = [(f"f{i}.mp4", "fall", 1, "TP", f"{40 + i}") for i in range(10)]
    rows_p += [(f"a{i}.mp4", "adl", 0, "TN", f"{42 + i}") for i in range(10)]
    rows_g = [(r[0], r[1], r[2], r[3], f"{float(r[4]) / 2:.2f}") for r in rows_p]   # pose = 2x
    write_csv(tmp_path / "p.csv", rows_p, "pose")
    write_csv(tmp_path / "g.csv", rows_g, "gmm")
    buf, old = io.StringIO(), sys.argv
    sys.argv = ["compare", str(tmp_path / "p.csv"), str(tmp_path / "g.csv")]
    try:
        with contextlib.redirect_stdout(buf):
            cm.main()
    finally:
        sys.argv = old
    out = buf.getvalue()
    assert "Hipótesis completa: CONFIRMADA" in out


def test_confusion_metrics():
    m = confusion_metrics({"TP": 9, "FN": 1, "FP": 2, "TN": 18})
    assert abs(m["sensibilidad"] - 0.9) < 1e-12 and abs(m["especificidad"] - 0.9) < 1e-12


# ------------------------------------------------------------- evaluación GMM sobre video real
def make_video(path, kind):
    W, H, FPS = 320, 240, 15
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), FPS, (W, H))
    assert vw.isOpened()
    rng = np.random.default_rng(0)

    def fr(rect=None):
        img = np.clip(np.full((H, W, 3), 90) + rng.normal(0, 2, (H, W, 3)), 0, 255).astype(np.uint8)
        if rect:
            x0, y0, x1, y1 = rect
            img[y0:y1, x0:x1] = 230
        return img

    stand, lie = (150, 70, 170, 170), (120, 190, 200, 210)
    frames = [fr()] * 40 + [fr(stand)] * 20
    if kind == "fall":
        frames += [fr(tuple(int(stand[i] + (lie[i] - stand[i]) * k / 3) for i in range(4))) for k in (1, 2, 3)]
        frames += [fr(lie)] * (FPS * 8)
    else:
        frames += [fr(stand)] * (FPS * 8)
    for f in frames:
        vw.write(f)
    vw.release()


def test_gmm_evaluation_on_real_video_files(tmp_path):
    from core.config import Settings
    make_video(tmp_path / "fall.avi", "fall")
    make_video(tmp_path / "adl.avi", "adl")
    s = Settings.from_dict({})
    alarm_f, _, fps_f = RUNNERS["gmm"](tmp_path / "fall.avi", s)
    alarm_a, _, fps_a = RUNNERS["gmm"](tmp_path / "adl.avi", s)
    assert alarm_f is True and alarm_a is False
    assert fps_f > 0 and fps_a > 0


# ------------------------------------------------------------- analizador de bitácora (formato real)
def test_analyze_log_parses_real_dispatcher_and_health_lines(tmp_path):
    from adapters.alert_dispatcher import AlertDispatcher, AlertEvent
    from core.logging_setup import setup_logging
    from core.sysinfo import health_line

    log_file = tmp_path / "fall_detector.log"
    setup_logging("INFO", str(log_file))

    class Ok:
        def publish_json(self, *a, **k): return True
        def send_alert(self, *a, **k): return True

    d = AlertDispatcher(Ok(), Ok())
    d.start()
    for _ in range(3):
        d.submit(AlertEvent("FALL_DETECTED", "{}", "txt"))
    end = time.time() + 5
    while d.pending_count() and time.time() < end:
        time.sleep(0.02)
    d.stop(1.0)
    logging.getLogger("main").info(health_line(14.8, 52.0, 231.0, 0))
    logging.getLogger("main").info(health_line(15.2, None, None, 0))
    logging.getLogger("core.fsm_fall").info("FSM INMOVILIDAD -> ALARMA (inmovilidad 5.0 s) t=9.00s")
    for h in logging.getLogger().handlers:
        h.flush()

    r = analyze_log.parse(analyze_log.read_lines(log_file))
    assert len(r["lat"]) == 3 and max(r["lat"]) < 3.0
    assert r["fps"] == [14.8, 15.2] and r["rss"] == [231.0] and r["temp"] == [52.0]
    assert r["alarms"] == 1


# ------------------------------------------------------------- auditoría Cero-Disco
def test_audit_detects_new_media_only(tmp_path):
    old = tmp_path / "viejo.jpg"
    old.write_bytes(b"x")
    os.utime(old, (1, 1))
    since = time.time() - 1
    (tmp_path / "nuevo.png").write_bytes(b"x")
    (tmp_path / "nota.txt").write_text("x")
    hits = audit_privacy.find_new_media(since, [str(tmp_path)])
    assert [os.path.basename(h) for h in hits] == ["nuevo.png"]
