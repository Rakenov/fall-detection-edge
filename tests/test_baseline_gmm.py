import numpy as np

from core.baseline_gmm import GmmDetectionPipeline, GmmFrontEnd
from core.fsm_fall import FsmConfig

W, H, FPS = 640, 480, 15
rng = np.random.default_rng(0)


def frame(rect=None):
    img = np.full((H, W, 3), 90, np.uint8)
    img = np.clip(img + rng.normal(0, 2, img.shape), 0, 255).astype(np.uint8)
    if rect:
        x0, y0, x1, y1 = rect
        img[y0:y1, x0:x1] = 230
    return img


STAND = (300, 150, 340, 350)     # 40 x 200
LIE = (240, 380, 400, 420)       # 160 x 40


def lerp(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(4))


def test_silhouette_features_standing_and_lying():
    fe = GmmFrontEnd(warmup_frames=10)
    t = 0.0
    for _ in range(15):
        fe.update(frame(), t); t += 1 / FPS
    f = None
    for _ in range(5):
        f = fe.update(frame(STAND), t); t += 1 / FPS
    assert f is not None and f.theta_deg < 10 and f.aspect_ratio < 0.5
    fe2 = GmmFrontEnd(warmup_frames=10)
    t = 0.0
    for _ in range(15):
        fe2.update(frame(), t); t += 1 / FPS
    for _ in range(5):
        f = fe2.update(frame(LIE), t); t += 1 / FPS
    assert f.theta_deg > 80 and f.aspect_ratio > 2


def run(seq):
    pipe = GmmDetectionPipeline(FsmConfig(), warmup_frames=10)
    t, alarms = 0.0, 0
    for img in seq:
        alarms += pipe.process(img, t).alarm
        t += 1 / FPS
    return alarms


def test_gmm_pipeline_alarms_on_fall_and_stays_quiet_otherwise():
    base = [frame()] * 20
    fall = base + [frame(STAND)] * 15
    fall += [frame(lerp(STAND, LIE, k / 3)) for k in range(1, 4)]
    fall += [frame(LIE)] * (FPS * 8)
    assert run(fall) == 1
    walk = base + [frame(STAND)] * (FPS * 10)
    assert run(walk) == 0
